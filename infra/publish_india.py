"""Verify the pinned compact release and optionally publish it to the private pilot prefix."""

import argparse
import base64
import concurrent.futures
import hashlib
import json
import sys
from pathlib import Path

import boto3

from deploy_india import ROOT, STACK, REGION, outputs

sys.path.insert(0, str(ROOT / "backend"))
from continuum.compact import MANIFEST_SHA256, PREFIX
from continuum.synthetic.export import verify


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=ROOT / "infra/build/india-compact")
    cli.add_argument("--publish", action="store_true", help="Create missing objects only")
    args = cli.parse_args()
    raw = (args.root / "manifest.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != MANIFEST_SHA256:
        cli.error("The manifest differs from the application release")
    meta = json.loads(raw)
    names = ["reference.json", *[name + ".parquet" for name in meta["tables"]], *meta["historyFiles"]]
    if args.publish:
        verify(args.root)
    bucket = outputs(STACK)["EvidenceBucket"]
    s3 = boto3.client("s3", region_name=REGION)

    def check(name):
        data = (args.root / name).read_bytes()
        digest = base64.b64encode(hashlib.sha256(data).digest()).decode()
        target = {"Bucket": bucket, "Key": PREFIX + name}
        try:
            obj = s3.head_object(**target, ChecksumMode="ENABLED")
        except s3.exceptions.ClientError as exc:
            if not args.publish or exc.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
                raise
            s3.put_object(**target, Body=data, ChecksumSHA256=digest, IfNoneMatch="*")
            obj = s3.head_object(**target, ChecksumMode="ENABLED")
        if digest != obj.get("ChecksumSHA256") or len(data) != obj["ContentLength"]:
            raise ValueError("Mismatched published file " + name)
        return len(data)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        sizes = list(pool.map(check, names))
    sizes.append(check("manifest.json"))
    print("Verified", len(sizes), "files and", sum(sizes), "bytes against S3 checksums")


if __name__ == "__main__":
    main()
