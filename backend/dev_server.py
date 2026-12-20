"""Continuum server: runs the same Lambda handlers without AWS.

  python dev_server.py            -> http://localhost:8787  (API + /agent)

Hosted (Railway, Docker): HOST=0.0.0.0, PORT from the platform, and
STATIC_DIR=<frontend/dist> so one service serves the web app, the API and the
planner from the same origin. AGENT_RATE_LIMIT (questions per client per hour)
and AGENT_DAILY_CAP (questions per day overall) bound what the public planner
can spend.

Stock is held in memory and persisted to .localdb.json. The agent runs on Groq
when GROQ_API_KEY is set, otherwise on Claude Code headless (Sonnet), which
calls back into /agent-tool through mcp_server.py; AGENT_PROVIDER=bedrock uses
Amazon Bedrock instead. If the model fails, the agent returns the deterministic
fallback answer.
"""
from __future__ import annotations

import json
import mimetypes
import os
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("LOCAL_DB_PATH", os.path.join(HERE, ".localdb.json"))

PORT = int(os.environ.get("PORT", 8787))
HOST = os.environ.get("HOST", "127.0.0.1")
if HOST in ("localhost", "127.0.0.1", "::1"):
    os.environ["CONTINUUM_LOCAL"] = "1"
STATIC_DIR = os.path.realpath(os.environ["STATIC_DIR"]) if os.environ.get("STATIC_DIR") else None
RATE = int(os.environ.get("AGENT_RATE_LIMIT", 20))
DAILY_CAP = int(os.environ.get("AGENT_DAILY_CAP", 300))
TYPES = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".html": "text/html",
         ".json": "application/json", ".png": "image/png", ".ico": "image/x-icon", ".woff2": "font/woff2"}
os.environ.setdefault("CONTINUUM_TOOL_URL", f"http://127.0.0.1:{PORT}/agent-tool")

from handlers import agent, api, national  # noqa: E402
from handlers import agent_tools  # noqa: E402


def tool_call(event):
    """Tool calls forwarded by the MCP bridge during an agent turn."""
    try:
        b = json.loads(event["body"] or "{}")
        out = agent_tools.call_tool(b["runId"], b["tool"], b.get("args") or {})
        return {"statusCode": 200, "body": json.dumps(out, default=str)}
    except (PermissionError, KeyError):
        return {"statusCode": 403, "body": json.dumps({"error": "unknown_run"})}


_hits: dict[str, deque] = {}
_day = {"date": None, "count": 0}
_rl_lock = threading.Lock()


def agent_allowed(client: str) -> bool:
    """Per-client hourly limit plus a daily cap on planner questions."""
    now = time.time()
    with _rl_lock:
        today = time.strftime("%Y-%m-%d")
        if _day["date"] != today:
            _day.update(date=today, count=0)
        q = _hits.setdefault(client, deque())
        while q and now - q[0] > 3600:
            q.popleft()
        if len(q) >= RATE or _day["count"] >= DAILY_CAP:
            return False
        q.append(now)
        _day["count"] += 1
        return True


def static_file(path: str):
    """A file from the built web app, or None. Never leaves STATIC_DIR."""
    if not STATIC_DIR:
        return None
    rel = "index.html" if path in ("", "/") else path.lstrip("/")
    full = os.path.realpath(os.path.join(STATIC_DIR, rel))
    if not full.startswith(STATIC_DIR + os.sep) or not os.path.isfile(full):
        return None
    return full


class H(BaseHTTPRequestHandler):
    def _cors(self):
        origin = self.headers.get("origin", "")
        if urlparse(origin).hostname in ("localhost", "127.0.0.1", "::1"):
            self.send_header("access-control-allow-origin", origin)
        self.send_header("access-control-allow-headers", "content-type,x-officer")
        self.send_header("access-control-allow-methods", "GET,POST,OPTIONS")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def _handle(self, method):
        u = urlparse(self.path)
        origin = self.headers.get("origin")
        if origin and urlparse(origin).hostname not in ("localhost", "127.0.0.1", "::1"):
            return self._send(403, b'{"error":"local_only"}', "application/json")
        if method == "GET" and STATIC_DIR:
            if u.path == "/config.json":  # same origin: the web app calls this server directly
                return self._send(200, json.dumps({"apiUrl": "", "agentUrl": "/agent"}).encode(), "application/json")
            f = static_file(u.path)
            if f:
                ctype = TYPES.get(os.path.splitext(f)[1]) or mimetypes.guess_type(f)[0] or "application/octet-stream"
                with open(f, "rb") as fh:
                    return self._send(200, fh.read(), ctype,
                                      "no-cache" if f.endswith(".html") else "public, max-age=31536000, immutable")
        n = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(n).decode() if n else ""
        if u.path == "/agent-tool" and self.client_address[0] not in ("127.0.0.1", "::1"):
            return self._send(403, b'{"error":"forbidden"}', "application/json")
        if u.path == "/agent" and method == "POST":
            client = (self.headers.get("x-forwarded-for") or self.client_address[0]).split(",")[0].strip()
            if not agent_allowed(client):
                return self._send(429, json.dumps({"error": "rate_limited", "message":
                                  "The planner has reached its question limit; try again later."}).encode(),
                                  "application/json")
        event = {"rawPath": u.path, "queryStringParameters": dict(parse_qsl(u.query)), "body": body,
                 "headers": dict(self.headers), "requestContext": {"http": {"method": method}}}
        fn = national.handler if u.path.startswith("/v2/") else {"/agent": agent.handler, "/agent-tool": tool_call}.get(u.path, api.handler)
        try:
            res = fn(event)
        except Exception as e:  # answer instead of dropping the connection (the proxy would report 502)
            sys.stderr.write(f"error on {method} {u.path}: {e!r}\n")
            res = {"statusCode": 500, "body": json.dumps({"error": "internal", "message": "Request failed."})}
        self._send(res["statusCode"], res.get("body", "").encode(), "application/json")

    def _send(self, status, payload, ctype, cache=None):
        self.send_response(status)
        self._cors()
        self.send_header("content-type", ctype)
        if cache:
            self.send_header("cache-control", cache)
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
    print(f"Continuum on http://{HOST}:{PORT}  (store: {os.environ['LOCAL_DB_PATH']}, web: {STATIC_DIR or 'not served'})",
          flush=True)
    ThreadingHTTPServer((HOST, PORT), H).serve_forever()
