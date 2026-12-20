"""Batch/CodeBuild entry point for generating and publishing one national district shard."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from .export import generate
from .network import DAYS, VERSION, directory
from .validation import check


def _key_prefix(bucket, run_id, index, count):
    check(re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket), "Provide a plain S3 bucket name")
    check(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_id), "Invalid run identifier")
    check(0 <= index < count <= len(directory()[1]), "Invalid shard")
    return f"synthetic/{VERSION}/{run_id}/shard-{index:04}-of-{count:04}/"


def publish(client, root: Path, bucket: str, run_id: str, index: int, count: int):
    """Publish generated files only. A failed run never makes a new manifest visible."""
    prefix = _key_prefix(bucket, run_id, index, count)
    manifest = root / "manifest.json"
    meta = json.loads(manifest.read_bytes())
    check((meta["datasetId"], meta["profile"], meta["shardIndex"], meta["shardCount"], meta["format"]) ==
          (VERSION, "full", index, count, "parquet"), "Manifest belongs to another shard")
    check({"facilities", "observations", "positions"} <= meta["tables"].keys() <=
          {"facilities", "observations", "positions", "movements", "lanes", "telemetry"},
          "Unexpected public tables")
    payloads = [root / "reference.json", *(root / f"{name}.parquet" for name in sorted(meta["tables"])), manifest]
    check(all(path.is_file() and not path.is_symlink() for path in payloads), "Incomplete export")
    for path in payloads:
        with path.open("rb") as f:
            sha = hashlib.file_digest(f, "sha256").digest()
            f.seek(0)
            key = prefix + path.name
            try:
                client.put_object(
                    Bucket=bucket, Key=key, Body=f, IfNoneMatch="*",
                    ChecksumSHA256=base64.b64encode(sha).decode("ascii"),
                    Metadata={"sha256": sha.hex(), "dataset": VERSION},
                    ContentType="application/json" if path.suffix == ".json" else "application/vnd.apache.parquet",
                )
            except client.exceptions.ClientError as exc:
                if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 412:
                    raise
                # A retried worker may see earlier uploads. Accept only byte-identical data.
                head = client.head_object(Bucket=bucket, Key=key)
                check(head.get("Metadata", {}).get("sha256") == sha.hex(),
                      f"Conflicting export at {key}. Use a new run identifier.")
    return f"s3://{bucket}/{prefix}manifest.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--shard-index", type=int, default=os.environ.get("AWS_BATCH_JOB_ARRAY_INDEX"))
    parser.add_argument("--shard-count", type=int, default=len(directory()[1]))
    parser.add_argument("--days", type=int, default=DAYS)
    parser.add_argument("--telemetry", action="store_true")
    args = parser.parse_args()
    if args.shard_index is None:
        parser.error("Supply --shard-index or set AWS_BATCH_JOB_ARRAY_INDEX")
    _key_prefix(args.bucket, args.run_id, args.shard_index, args.shard_count)
    import boto3
    with tempfile.TemporaryDirectory(prefix="continuum-shard-") as tmp:
        root = Path(tmp) / "public"
        generate(profile="full", days=args.days, shard_index=args.shard_index, shard_count=args.shard_count,
                 output=root, fmt="parquet", telemetry=args.telemetry)
        print(publish(boto3.client("s3"), root, args.bucket, args.run_id, args.shard_index, args.shard_count))


if __name__ == "__main__":
    main()
