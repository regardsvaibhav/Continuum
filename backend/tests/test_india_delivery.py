from pathlib import Path
import importlib.util

import pytest
from continuum import compact, national
from continuum.repo import LocalRepo
from continuum.service import ApiError
from handlers import national as api, outbox


SCOPE = {"facilityId": "FAC-369-001", "productId": "AMX500", "delay": 4}
PERSON = {"id": "p1", "role": "planner", "local": True}


def test_compact_supply_routes():
    for state in compact.overview()["states"]:
        district = compact.districts(state["stateCode"])[0]["districtCode"]
        site = f"FAC-{district}-001"
        route = compact.routes(site, "INSR")
        legs = route["current"]["legs"]
        assert legs[0]["from"] == route["supplier"] and legs[-1]["to"] == site
        assert all(a["to"] == b["from"] for a, b in zip(legs, legs[1:]))
        assert route["current"]["capacity"] == min(e["capacity"] for e in legs)
        detour = compact.routes(site, "INSR", [legs[-1]["segmentId"]])["current"]
        assert detour and detour["minutes"] >= route["normal"]["minutes"]
        assert legs[-1]["segmentId"] != detour["legs"][-1]["segmentId"]
    with pytest.raises(ValueError):
        compact.routes(site, "INSR", ["unknown"])


def test_approved_notice_and_outbox(monkeypatch):
    monkeypatch.setenv("FORECAST_QUEUE", "isolated")
    r = LocalRepo()
    note = next(x for x in compact.advisories(SCOPE["facilityId"]) if x["bulletinId"] == "OD-2")
    body = {**SCOPE, "bulletinId": "OD-2", "note": note["text"]}
    for invalid in [{"bulletinId": "OD-1"}, {"note": "modified"}, {"facilityId": "FAC-369-002"}]:
        with pytest.raises(ApiError):
            national.request_forecast(r, PERSON, {**body, **invalid})
    run = national.request_forecast(r, PERSON, body)
    assert run["status"] == "queued"
    assert len(outbox.message(run)["series"]) == 90
    assert api.handle(r, PERSON, "GET", "runs", SCOPE)[0]["id"] == run["id"]
    with pytest.raises(ValueError):
        outbox.message({**run, "historyHash": "bad"})
    result = {
        "steered": [{"p50": 400}] * 28,
        "model": "test",
        "steering": "applied",
        "translator": "zai.glm-5",
    }
    r.transact([{"update": ("FORECAST", run["id"]), "set": {"status": "ready", "result": result}}])
    trial = {**SCOPE, "forecastId": run["id"], "branch": "steered"}
    with pytest.raises(ApiError):
        national.evaluate(r, PERSON, trial)
    a = national.evaluate(r, PERSON, {**trial, "reviewed": True})
    assert a["evidence"]["translator"] == "zai.glm-5"
    assert a["evidence"]["origin"] == "published notice"
    assert a["demand"] == [400.0] * a["days"]


def test_retry_draft_is_unique():
    r = LocalRepo()
    preview = national.evaluate(r, PERSON, SCOPE)
    payload = {**SCOPE, "previewId": preview["previewId"], "requestId": "retry-001"}
    assert national.create(r, PERSON, payload) == national.create(r, PERSON, payload)
    assert len(r.query("EVENTS")) == 1
    with pytest.raises(ApiError):
        national.create(r, PERSON, {**payload, "delay": 3})


def test_holdout_scoring_keeps_zeros():
    worker = Path(__file__).resolve().parents[2] / "infra/forecast/inference.py"
    spec = importlib.util.spec_from_file_location("forecast_worker", worker)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rows = [{"date": str(i), "unitsIssued": 10, "stockout": False} for i in range(90)]
    rows[-3]["unitsIssued"] = 0
    rows[-2]["unitsIssued"] = None
    rows[-1]["stockout"] = True
    out = module.backtest(rows, [{"p50": 10, "p10": 8, "p90": 12}] * 14)
    assert out == {
        "start": "76",
        "end": "89",
        "observed": 12,
        "mae": 0.83,
        "controlMae": 0.83,
        "coverage": 91.7,
    }
