"""Build the Lambda layer for the planning agent (Linux x86_64 wheels, Python 3.12).

Run from the repo root:  python infra/build_agent_layer.py
No Docker needed: uv resolves and downloads Linux wheels for the Lambda platform, also from Windows or macOS.
"""
import shutil
import subprocess
from pathlib import Path

# Pinned to the version the tests run on: older releases do not pass context variables to tools.
STRANDS = "strands-agents==1.70.0"
OUT = Path(__file__).resolve().parent / "build" / "agent_layer"
TARGET = OUT / "python"

if OUT.exists():
    shutil.rmtree(OUT)
TARGET.mkdir(parents=True)
cmd = ["uv", "pip", "install", STRANDS, "--target", str(TARGET), "--python-platform", "x86_64-manylinux_2_34",
       "--python-version", "3.12", "--only-binary", ":all:", "--quiet"]
print(" ".join(cmd))
subprocess.check_call(cmd)
for junk in list(TARGET.rglob("__pycache__")) + list(TARGET.glob("*.dist-info/RECORD")):
    shutil.rmtree(junk, ignore_errors=True) if junk.is_dir() else junk.unlink()
size = sum(f.stat().st_size for f in TARGET.rglob("*") if f.is_file()) / 1e6
print(f"Layer ready: {TARGET} ({size:.1f} MB unzipped; Lambda limit 250 MB)")
