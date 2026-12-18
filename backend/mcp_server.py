"""MCP bridge for the planning agent when Claude Code runs it headless.

Claude Code starts this script as a stdio MCP server. It advertises the same
tool catalogue as the Bedrock agent (names, arguments and docstrings come from
handlers/agent_tools.py) and forwards every call to the local API process,
which owns the store and the turn's trace. It holds no data itself.

Environment (set by handlers/agent.py for each turn):
  CONTINUUM_TOOL_URL  http://127.0.0.1:<port>/agent-tool
  CONTINUUM_RUN_ID    one-time id for this turn; calls with any other id are refused
"""
from __future__ import annotations

import functools
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mcp.server.mcpserver import MCPServer  # noqa: E402  (mcp 2.x)

from handlers import agent_tools as T  # noqa: E402

URL = os.environ["CONTINUUM_TOOL_URL"]
RUN_ID = os.environ["CONTINUUM_RUN_ID"]

mcp = MCPServer("continuum")


def _forward(fn):
    @functools.wraps(fn)  # keeps the signature and docstring, which become the tool schema
    def call(**kwargs):
        body = json.dumps({"runId": RUN_ID, "tool": fn.__name__, "args": kwargs}).encode()
        req = urllib.request.Request(URL, data=body, headers={"content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as res:
                return json.loads(res.read())
        except Exception as e:  # report it to the model instead of crashing the server
            return {"error": "tool_unreachable", "message": str(e)}
    return call


for _fn in T.TOOLS:
    mcp.tool()(_forward(_fn))

if __name__ == "__main__":
    mcp.run()
