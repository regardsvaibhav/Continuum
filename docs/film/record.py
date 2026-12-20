"""From the repo root run python docs/film/record.py --local or --aws."""
import argparse
import getpass
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
def main():
    p = argparse.ArgumentParser(description="Continuum film capture with Chrome and Playwright")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--local', action='store_true', help='Isolated ledger, including role handoffs')
    mode.add_argument('--aws', action='store_true', help='CloudFront, no business writes or new forecast jobs')
    p.add_argument('--stills', action='store_true', help='PNG only, no FFmpeg required')
    p.add_argument('--ask', action='store_true', help='Also send two planner questions on AWS (model usage and audit entries)')
    args = p.parse_args()
    env = dict(os.environ)
    supplied = env.pop('CONTINUUM_PASSWORD', None)
    cmd = ['node','docs/film/record.mjs']
    if args.stills:
        cmd.append('--stills')
    if args.aws:
        if not supplied and (not sys.stdin.isatty() or not sys.stdout.isatty()):
            raise SystemExit("Use an interactive console or inject CONTINUUM_PASSWORD from the secret store.")
        secret = supplied or getpass.getpass('Planner password (hidden): ')
        if not secret:
            raise SystemExit('Missing planner password')
        if args.ask:
            cmd.append('--ask')
        return subprocess.run(cmd+['--aws'],cwd=ROOT,env=env,input=secret,text=True,encoding='utf-8').returncode

    for key in ('TABLE_NAME','RUN_BUCKET','FORECAST_QUEUE','PLANNER_MODEL','AWS_LAMBDA_FUNCTION_NAME'):
        env.pop(key,None)
    if not (ROOT/'frontend/dist/index.html').exists():
        raise SystemExit('Build frontend first with npm --prefix frontend run build')
    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port = sock.getsockname()[1]
        sock.close()
        url = f'http://127.0.0.1:{port}/'
        env.update(HOST='127.0.0.1',PORT=str(port),STATIC_DIR=str(ROOT/'frontend/dist'),
                   LOCAL_DB_PATH=str(Path(folder)/'ledger.json'))
        py = ROOT/('backend/.venv/Scripts/python.exe' if os.name=='nt' else 'backend/.venv/bin/python')
        server = subprocess.Popen([str(py) if py.exists() else sys.executable,'-B','backend/dev_server.py'],
                                  env=env,cwd=ROOT,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise SystemExit('Local backend exited. Check backend dependencies.')
                try:
                    with urllib.request.urlopen(url,timeout=2) as r:
                        if r.status == 200:
                            break
                except OSError:
                    time.sleep(.25)
            else:
                raise SystemExit('Local backend startup timeout')
            return subprocess.run(cmd+['--local',url],cwd=ROOT,env=env).returncode
        finally:
            server.terminate()
            server.wait(timeout=10)
if __name__ == '__main__':
    sys.exit(main())
