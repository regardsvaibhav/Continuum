"""Package only the forecast runtime. Build an immutable image with the pilot's CodeBuild project."""
import tempfile
import time
import zipfile
from pathlib import Path

from deploy_india import ROOT, aws, outputs


def main():
    config = outputs("ContinuumIndiaForecastBuild")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "forecast.zip"
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name in ["Dockerfile", "inference.py", "weights.py"]:
                archive.write(ROOT / "infra/forecast" / name, name)
        aws("s3", "cp", str(path), f"s3://{config['Bucket']}/source/forecast.zip", "--only-show-errors")
    job = aws("codebuild", "start-build", "--project-name", config["Builder"], output=True)["build"]
    while job["buildStatus"] == "IN_PROGRESS":
        print(job["id"], job["currentPhase"], flush=True)
        time.sleep(20)
        job = aws("codebuild", "batch-get-builds", "--ids", job["id"], output=True)["builds"][0]
    if job["buildStatus"] != "SUCCEEDED":
        raise SystemExit(f"Build {job['id']} ended with {job['buildStatus']}")
    print("Use --build", job["buildNumber"])


if __name__ == "__main__":
    main()
