"""Relay a committed, immutable forecast input from DynamoDB Streams to SQS."""

import json
import os

from continuum import compact
from continuum.reference import canonical_hash


def message(row):
    if row["datasetId"] != compact.VERSION:
        raise ValueError("Unexpected release")
    history = compact.history(row["facilityId"], row["productId"])
    if canonical_hash(history) != row["historyHash"] or history[-1]["date"] != row["cutoff"]:
        raise ValueError("Forecast inputs have changed")
    return {"id": row["id"], "series": history, "note": row["context"], "horizon": int(row["horizon"])}


def handler(event, context):
    import boto3
    from boto3.dynamodb.types import TypeDeserializer

    decode = TypeDeserializer().deserialize
    client = boto3.client("sqs")
    for record in event["Records"]:
        if record["eventName"] != "INSERT":
            continue
        row = {k: decode(v) for k, v in record["dynamodb"]["NewImage"].items()}
        if row["pk"] == "FORECAST" and row["status"] == "queued":
            client.send_message(QueueUrl=os.environ["FORECAST_QUEUE"], MessageBody=json.dumps(message(row)))
