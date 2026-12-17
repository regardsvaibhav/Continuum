"""Build the Lambda layer for the planning agent (Linux x86_64 wheels, Python 3.12).

Run from the repo root:  python infra/build_agent_layer.py
No Docker needed: pip downloads manylinux wheels for the Lambda platform.
"""
import shutil
import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent / "build" / "agent_layer"
TARGET = OUT / "python"

if OUT.exists():
    shutil.rmtree(OUT)
TARGET.mkdir(parents=True)
cmd = [sys.executable, "-m", "pip", "install", "strands-agents", "--target", str(TARGET),
       "--platform", "manylinux2014_x86_64", "--implementation", "cp", "--python-version", "3.12",
       "--only-binary=:all:", "--upgrade", "--quiet"]
print(" ".join(cmd))
subprocess.check_call(cmd)
for junk in list(TARGET.rglob("__pycache__")) + list(TARGET.glob("*.dist-info/RECORD")):
    shutil.rmtree(junk, ignore_errors=True) if junk.is_dir() else junk.unlink()
size = sum(f.stat().st_size for f in TARGET.rglob("*") if f.is_file()) / 1e6
print(f"Layer ready: {TARGET} ({size:.1f} MB unzipped; Lambda limit 250 MB)")
