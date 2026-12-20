"""Chronos-3 CPU worker. The API queues immutable jobs. Only this worker writes results."""
import datetime as dt
import base64
from dataclasses import asdict
import functools
import json
import logging
import math
import os
import tempfile
from pathlib import Path

import boto3

MODEL = "amazon/chronos-3-base"
REVISION = "b65dbfd2bd25406babf520e5da5a13a5e94beca2"


@functools.lru_cache(maxsize=1)
def load_encoder(config):
    import torch
    from chronos.chronos3.config import Chronos3TextConfig
    from chronos.chronos3.text import Chronos3TextEncoder
    torch.set_num_threads(2)
    return Chronos3TextEncoder(Chronos3TextConfig(**json.loads(config)), device="cpu", dtype=torch.bfloat16)


def encode(event, context):
    # The encoder has its own memory budget and no access to data, queues, or Bedrock.
    encoder = load_encoder(json.dumps(event["config"],sort_keys=True))
    vectors = encoder._embed(event["texts"])
    return [base64.b64encode(v.float().numpy().tobytes()).decode("ascii") for v in vectors]


def remote_vectors(config, texts):
    import torch
    from botocore.config import Config
    client = boto3.client("lambda",config=Config(read_timeout=360,retries={"max_attempts":0}))
    response = client.invoke(FunctionName=os.environ["ENCODER_FUNCTION"],
                             Payload=json.dumps({"config":asdict(config),"texts":texts}).encode())
    vectors = json.load(response["Payload"])
    if response.get("FunctionError") or len(vectors)!=len(texts):
        raise RuntimeError("Chronos embedding service failed")
    return [torch.frombuffer(bytearray(base64.b64decode(v)),dtype=torch.float32).reshape(-1,config.embed_dim)
            for v in vectors]


@functools.lru_cache(maxsize=1)
def pipeline():
    import torch
    from chronos import Chronos3Pipeline
    from chronos.chronos3.text import Chronos3TextEncoder
    torch.set_num_threads(2)
    pipe = Chronos3Pipeline.from_pretrained(MODEL, device_map="cpu")
    pipe.text_encoder = Chronos3TextEncoder(pipe.model.text_config, device="cpu", dtype=torch.bfloat16)
    if os.getenv("ENCODER_FUNCTION"):
        pipe.text_encoder._embed = functools.partial(remote_vectors,pipe.model.text_config)
    return pipe


def backtest(series, predictions):
    # Score only reported unconstrained issues. The last 14 days never enter this training window.
    truth = series[-14:]
    recent = [x["unitsIssued"] for x in series[:-14][-7:] if not x.get("stockout") and x["unitsIssued"] is not None]
    pairs = [(x["unitsIssued"], y) for x,y in zip(truth,predictions,strict=True)
             if not x.get("stockout") and x["unitsIssued"] is not None]
    report = {"start":truth[0]["date"], "end":truth[-1]["date"], "observed":len(pairs)}
    if pairs:
        report["mae"]=round(sum(abs(x-y["p50"]) for x,y in pairs)/len(pairs),2)
        report["coverage"]=round(100*sum(y["p10"]<=x<=y["p90"] for x,y in pairs)/len(pairs),1)
        if recent:
            report["controlMae"]=round(sum(abs(x-sum(recent)/len(recent)) for x,_ in pairs)/len(pairs),2)
    return report


def forecast(series, note, horizon):
    import pandas as pd
    from chronos.chronos3.text import BedrockTranslator
    model = pipeline()
    frame = pd.DataFrame({"item_id": "series", "timestamp": pd.to_datetime([r["date"] for r in series]),
                          "target": [r["unitsIssued"] if not r.get("stockout") else float("nan") for r in series]})
    def predict(text=None, data=frame, days=horizon):
        prediction = model.predict_df(data, prediction_length=days, quantile_levels=[.1,.5,.9],
                                      text=text, cross_learning=False, context_upsampling=False,
                                      symmetric_averaging=False, trend_differencing=False)
        rows = []
        for row in prediction.to_dict("records"):
            values = [float(row[k]) for k in ("0.1", "0.5", "0.9")]
            if not all(math.isfinite(v) for v in values) or values != sorted(values):
                raise ValueError("Invalid forecast")
            rows.append(dict(zip(("p10","p50","p90"), [round(max(0.,v),2) for v in values])))
        return rows
    out = {"model": MODEL, "revision": REVISION, "baseline": predict(), "steered": None,
           "steering": "not_requested", "translator": None}
    out["backtest"] = backtest(series,predict(data=frame.iloc[:-14].copy(),days=14))
    if note:
        out["translator"] = os.environ["TRANSLATOR"]
        try:
            from botocore.config import Config
            client = boto3.client("bedrock-runtime",config=Config(read_timeout=60,retries={"max_attempts":0}))
            translator = BedrockTranslator(out["translator"], client=client, context_length=model.model_context_length,
                                           max_workers=1, max_attempts=2, max_tokens=4096, cache_prompt=False)
            texts = translator.translate_df(frame, note, prediction_length=horizon)
            item = texts.items.get("series")
            if not item or not item.statements:
                out["steering"] = "unavailable" if texts.failures else "no_applicable_signal"
            elif len(item.statements)>5 or any(s.type=="censor" or any(a < 0 or b >= horizon for a,b in s.episodes)
                     for s in item.statements):
                out["steering"] = "rejected_bounds"
            else:
                with tempfile.TemporaryDirectory() as tmp:
                    f = Path(tmp) / "statements.json"
                    texts.save(f)
                    out["translation"] = json.loads(f.read_text())
                out["steered"] = predict(texts)
                out["steering"] = "applied"
        except Exception:
            logging.exception("Translation or encoding failed")
            out["steering"] = "unavailable"
    return out


def handler(event, context):
    s3 = boto3.client("s3")
    bucket = os.environ["RUN_BUCKET"]
    for record in event["Records"]:
        job = json.loads(record["body"])
        run = job["id"]
        try:
            result = forecast(job["series"], job.get("note"), job["horizon"])
        except Exception:
            logging.exception("Forecast failed")
            if int(record["attributes"]["ApproximateReceiveCount"]) < 2:
                raise
            result = {"error": "inference_failed"}
        result.update(id=run, completedAt=dt.datetime.now(dt.timezone.utc).isoformat())
        try:
            s3.put_object(Bucket=bucket, Key=f"forecast/{run}.json", IfNoneMatch="*",
                          Body=json.dumps(result, allow_nan=False).encode(), ContentType="application/json")
        except s3.exceptions.ClientError as exc:
            if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 412:
                raise
