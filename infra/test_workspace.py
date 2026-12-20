"""Build-independent browser test. Run after npm ci and npm run build."""
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory() as folder:
        env = dict(os.environ)
        for key in ["TABLE_NAME", "RUN_BUCKET", "FORECAST_QUEUE", "PLANNER_MODEL", "AWS_LAMBDA_FUNCTION_NAME"]:
            env.pop(key, None)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        env.update(HOST="127.0.0.1", PORT=str(port), STATIC_DIR=str(ROOT / "frontend/dist"),
                   TEST_URL=f"http://127.0.0.1:{port}/", LOCAL_DB_PATH=str(Path(folder) / "test.json"))
        (ROOT / "infra/build").mkdir(exist_ok=True)
        server = subprocess.Popen([sys.executable, "-B", "backend/dev_server.py"], cwd=ROOT, env=env)
        try:
            for _ in range(60):
                try:
                    with urllib.request.urlopen(env["TEST_URL"], timeout=2) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(0.25)
                if server.poll() is not None:
                    raise RuntimeError("Local server exited")
            else:
                raise TimeoutError("Server did not start")
            subprocess.run(["node", "test.mjs"], cwd=ROOT / "frontend", env=env, check=True, timeout=140)
            subprocess.run(["node", "test-account.mjs"], cwd=ROOT / "frontend", env=env, check=True, timeout=60)
            subprocess.run(["node", "test-agent-panel.mjs"], cwd=ROOT / "frontend", env=env, check=True, timeout=100)
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
