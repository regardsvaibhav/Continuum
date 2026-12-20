"""Deploy only the isolated national staging stack using the AWS CLI."""

import argparse
import hashlib
import json
import subprocess
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STACK = "ContinuumIndiaPilot"
REGION = "ap-southeast-2"


def aws(*args, output=False):
    cmd = ["aws", *args, "--region", REGION, "--no-cli-pager"]
    if output:
        return json.loads(subprocess.check_output([*cmd, "--output", "json"]))
    subprocess.run(cmd, check=True)


def outputs(stack):
    rows = aws("cloudformation", "describe-stacks", "--stack-name", stack, output=True)["Stacks"][0][
        "Outputs"
    ]
    return {x["OutputKey"]: x["OutputValue"] for x in rows}


def deploy(args, tmp):
    build = outputs("ContinuumIndiaForecastBuild")
    bucket = build["Bucket"]
    archive = tmp / "api.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for package in ("continuum", "handlers"):
            for path in sorted((ROOT / "backend" / package).rglob("*")):
                if path.suffix in (".py", ".csv", ".json") and "__pycache__" not in path.parts:
                    z.write(path, path.relative_to(ROOT / "backend"))
    key = "api/" + hashlib.sha256(archive.read_bytes()).hexdigest() + ".zip"
    aws("s3", "cp", str(archive), f"s3://{bucket}/{key}", "--only-show-errors")
    aws(
        "cloudformation",
        "deploy",
        "--template-file",
        str(ROOT / "infra/india.yaml"),
        "--stack-name",
        STACK,
        "--parameter-overrides",
        f"BuildBucket={bucket}",
        f"HandlerKey={key}",
        f"WorkerImage={build['Registry']}:build-{args.build}",
        f"Translator={args.translator}",
        "--capabilities",
        "CAPABILITY_IAM",
        "--tags",
        "project=continuum-india",
        "stage=staging",
        "--no-fail-on-empty-changeset",
    )


def web(tmp):
    out = outputs(STACK)
    base = "s3://" + out["SiteBucket"]
    dist = ROOT / "frontend/dist"
    config = tmp / "config.json"
    config.write_text(
        json.dumps(
            {
                "apiUrl": out["ApiUrl"],
                "login": out["Login"],
                "clientId": out["ClientId"],
                "userPoolId": out["UserPoolId"],
            }
        )
    )
    aws(
        "s3",
        "sync",
        str(dist),
        base,
        "--exclude",
        "index.html",
        "--cache-control",
        "public,max-age=31536000,immutable",
        "--only-show-errors",
    )
    for file in (config, dist / "index.html"):
        aws(
            "s3", "cp", str(file), base + "/" + file.name, "--cache-control", "no-store", "--only-show-errors"
        )
    aws(
        "cloudfront",
        "create-invalidation",
        "--distribution-id",
        out["DistributionId"],
        "--paths",
        "/",
        "/index.html",
        "/config.json",
    )
    print(out["SiteUrl"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", type=int, default=3)
    parser.add_argument("--translator", default="zai.glm-5", choices=["zai.glm-5"])
    parser.add_argument("--only", choices=["web", "api", "all"], default="all")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        if args.only != "web":
            deploy(args, Path(tmp))
        if args.only != "api":
            web(Path(tmp))
