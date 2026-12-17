"""Local server: runs the same Lambda handlers without AWS.

  python dev_server.py            -> http://localhost:8787  (API + /agent)

Stock is held in memory and persisted to .localdb.json. The agent needs AWS
credentials with Bedrock access; without them it returns the deterministic
fallback answer.
"""
from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("LOCAL_DB_PATH", os.path.join(HERE, ".localdb.json"))

from handlers import agent, api  # noqa: E402

PORT = int(os.environ.get("PORT", 8787))


class H(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("access-control-allow-origin", "*")
        self.send_header("access-control-allow-headers", "content-type,x-officer")
        self.send_header("access-control-allow-methods", "GET,POST,OPTIONS")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def _handle(self, method):
        u = urlparse(self.path)
        n = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(n).decode() if n else ""
        event = {"rawPath": u.path, "queryStringParameters": dict(parse_qsl(u.query)), "body": body,
                 "headers": dict(self.headers), "requestContext": {"http": {"method": method}}}
        fn = agent.handler if u.path == "/agent" else api.handler
        res = fn(event)
        payload = res.get("body", "").encode()
        self.send_response(res["statusCode"])
        self._cors()
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.command, self.path))


if __name__ == "__main__":
    print(f"Continuum local API on http://localhost:{PORT}  (store: {os.environ['LOCAL_DB_PATH']})")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
