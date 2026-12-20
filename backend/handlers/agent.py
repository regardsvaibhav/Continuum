"""Planning agent: Strands Agents SDK + Amazon Bedrock, or Claude Code headless.

Three providers run the same tools, prompt and number check:
  groq        Groq's OpenAI-compatible API (GROQ_API_KEY), tool loop below, no extra packages
  bedrock     Strands Agents SDK + Amazon Bedrock (the deployed Lambda)
  claude-cli  Claude Code headless (`claude -p`, Sonnet by default) calling the tools
              through the MCP bridge in mcp_server.py. Local runs only: it needs
              dev_server.py, which receives the forwarded tool calls.
AGENT_PROVIDER picks one. Default: bedrock on Lambda, else groq if GROQ_API_KEY is set, else claude-cli.

Deployed as a Lambda with a Function URL (agent turns can exceed API
Gateway's 30 s limit). If inference fails or times out, the response still
carries the deterministic comparison so the officer can keep working.
"""
from __future__ import annotations

import base64
import functools
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request

from continuum import service
from continuum.reference import get_reference
from continuum.repo import get_repo
from handlers import agent_tools as T

MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "us.amazon.nova-lite-v1:0")
REGION = os.environ.get("BEDROCK_REGION", os.environ.get("AWS_REGION", "us-east-1"))
PROVIDER = os.environ.get("AGENT_PROVIDER") or (
    "bedrock" if os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
    else "groq" if os.environ.get("GROQ_API_KEY") else "claude-cli")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
GROQ_URL = os.environ.get("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/") + "/chat/completions"
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "sonnet")
CLAUDE_TIMEOUT = int(os.environ.get("CLAUDE_TIMEOUT", "150"))
MCP_SERVER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mcp_server.py")

SYSTEM_PROMPT = """You are Continuum's planning assistant for a district medical supply officer in Kashmir.
You help decide whether stock will last until the next delivery during winter disruption, and which
authorised nearby facility can cover a gap.

Rules:
- Every quantity you state must come from a tool result in this turn. Never estimate or recall numbers.
- Never rely on earlier chat turns for stock levels; call tools again.
- Typical sequence: resolve_scope -> create_scenario (only if the officer changes assumptions) -> project_stock
  -> plan_transfers -> optionally save_draft_plan when the officer asks for a draft.
- The current scenario id in the context is already active: use it unless the officer asks for a change.
  create_scenario keeps every current condition you do not change.
- Start the answer with the conclusion, taken from the tools' "verdict" fields. Never contradict a verdict.
- For usual or normal conditions, call project_stock once with scenario_id "baseline"; do not create a scenario.
- Call save_draft_plan only when the officer asks to save or draft a plan.
- Call project_stock before stating demand, cover, delivery day or the safety reserve.
- Distinguish the demand gap (patients would go without) from the reserve gap (the safety buffer).
- Explain exclusions plainly (route closed, lot on hold, expires before use, no surplus).
- You cannot approve, reserve, dispatch or purchase anything. If asked to, say that the officer must
  approve in the Approvals screen, and offer to save a draft instead.
- If a tool fails or returns an error, say so explicitly and state what is missing.
- All data is synthetic. Keep answers under 170 words, use short bullet points, use the unit "units".
"""


def _build_agent():
    from strands import Agent, tool
    from strands.models import BedrockModel
    model = BedrockModel(model_id=MODEL_ID, region_name=REGION, temperature=0.1, max_tokens=900)
    return Agent(model=model, tools=[tool(f) for f in T.TOOLS], system_prompt=SYSTEM_PROMPT,
                 callback_handler=None)


def _visible(text: str) -> str:
    """Nova writes its reasoning in <thinking> tags; only the reply is for the officer."""
    text = re.sub(r"<thinking>.*?(</thinking>|\Z)", "", text, flags=re.S | re.I)
    return re.sub(r"</?(response|answer)>", "", text, flags=re.I).strip()


def _ask_bedrock(prompt, ctx):
    agent = _build_agent()
    answer = _visible(str(agent(prompt)))
    if not answer:  # reasoning only: ask once for the reply itself
        answer = _visible(str(agent("Write your reply to the officer now, without <thinking> tags.")))
    if not answer:
        raise RuntimeError("the model returned no reply")
    return answer, MODEL_ID


@functools.lru_cache(maxsize=1)
def _tool_specs():
    """OpenAI-style tool definitions, generated from the same signatures and docstrings as the MCP bridge."""
    import asyncio
    from mcp.server.mcpserver import MCPServer
    server = MCPServer("continuum-schemas")
    for fn in T.TOOLS:
        server.tool()(fn)
    return [{"type": "function", "function": {"name": t.name, "description": t.description or "",
                                              "parameters": t.input_schema}}
            for t in asyncio.run(server.list_tools())]


def _groq_post(body, key):
    req = urllib.request.Request(GROQ_URL, data=json.dumps(body).encode(), headers={
        "authorization": f"Bearer {key}", "content-type": "application/json", "user-agent": "continuum/1.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as res:
                return json.loads(res.read())
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:300]
            if e.code in (429, 500, 502, 503) and attempt < 2:
                time.sleep(min(float(e.headers.get("retry-after") or 2 * (attempt + 1)), 8))
                continue
            raise RuntimeError(f"Groq HTTP {e.code}: {detail}")


def _ask_groq(prompt, ctx):
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("GROQ_API_KEY is not set")
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}]
    run_id = T.open_run(ctx)
    try:
        for _ in range(T.MAX_TOOL_CALLS + 4):
            res = _groq_post({"model": GROQ_MODEL, "messages": messages, "tools": _tool_specs(),
                              "tool_choice": "auto", "temperature": 0.1, "max_completion_tokens": 1500}, key)
            msg = res["choices"][0]["message"]
            calls = msg.get("tool_calls") or []
            if not calls:
                return (msg.get("content") or "").strip(), f"{GROQ_MODEL} · Groq"
            messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
            for c in calls:
                try:
                    args = json.loads(c["function"].get("arguments") or "{}")
                    out = T.call_tool(run_id, c["function"]["name"], args if isinstance(args, dict) else {})
                except ValueError:
                    out = {"error": "bad_arguments", "message": "Arguments were not valid JSON."}
                messages.append({"role": "tool", "tool_call_id": c["id"],
                                 "content": json.dumps(out, default=str, separators=(",", ":"))})
        raise RuntimeError("the model did not finish within the tool budget")
    finally:
        T.close_run(run_id)


def _claude_bin():
    found = os.environ.get("CLAUDE_BIN") or shutil.which("claude")
    if found:
        return found
    # Claude Code installed only as the VS Code extension ships its CLI here.
    exe = "claude.exe" if os.name == "nt" else "claude"
    hits = sorted(glob.glob(os.path.join(os.path.expanduser("~"), ".vscode", "extensions",
                                         "anthropic.claude-code-*", "resources", "native-binary", exe)))
    if not hits:
        raise RuntimeError("Claude Code CLI not found; set CLAUDE_BIN")
    return hits[-1]


def _ask_claude(prompt, ctx):
    url = os.environ.get("CONTINUUM_TOOL_URL")
    if not url:
        raise RuntimeError("CONTINUUM_TOOL_URL is not set; run the agent through dev_server.py")
    run_id = T.open_run(ctx)
    cfg = {"mcpServers": {"continuum": {"command": sys.executable, "args": [MCP_SERVER],
                                        "env": {"CONTINUUM_TOOL_URL": url, "CONTINUUM_RUN_ID": run_id,
                                                "PYTHONIOENCODING": "utf-8"}}}}
    workdir = tempfile.mkdtemp(prefix="continuum-agent-")  # no project files or settings in reach
    cfg_path = os.path.join(workdir, "mcp.json")
    with open(cfg_path, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh)
    # Drop variables from a parent Claude Code session, but keep the auth token for hosted runs.
    env = {k: v for k, v in os.environ.items()
           if k == "CLAUDE_CODE_OAUTH_TOKEN" or not (k.startswith("CLAUDE_CODE_") or k == "CLAUDECODE")}
    cmd = [_claude_bin(), "-p", "--model", CLAUDE_MODEL, "--output-format", "json",
           "--system-prompt", SYSTEM_PROMPT,
           "--mcp-config", cfg_path, "--strict-mcp-config",
           "--tools", "",                       # no built-in tools: only the Continuum MCP tools
           "--allowedTools", "mcp__continuum",
           "--max-turns", str(T.MAX_TOOL_CALLS + 4),
           "--no-session-persistence"]
    try:
        p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                           timeout=CLAUDE_TIMEOUT, cwd=workdir, env=env)
    finally:
        T.close_run(run_id)
        shutil.rmtree(workdir, ignore_errors=True)
    try:
        out = json.loads(p.stdout)
    except ValueError:
        raise RuntimeError(f"claude exited {p.returncode}: {(p.stderr or p.stdout)[:300]}")
    if out.get("is_error") or out.get("subtype") != "success":
        raise RuntimeError(f"claude: {out.get('subtype')}: {str(out.get('result'))[:300]}")
    return str(out.get("result", "")).strip(), f"Claude {CLAUDE_MODEL} · Claude Code headless"


def _fallback(repo, scen, facility, product, reason):
    p = service.plan_transfers(repo, scen, facility, product)
    lines = "; ".join(f"{l['from']} lot {l['lot']}: {l['units']:,} units" for l in p["proposed"]) or "none needed"
    text = (f"The planning model is unavailable ({reason}). Deterministic result for {p['facilityName']}: "
            f"reserve gap before transfers {p['needUnits']:,.0f} units; proposed transfers: {lines}. "
            f"After transfers: unmet demand {p['unmetDemandUnits']:,.0f}, reserve gap {p['reserveGapUnits']:,.0f}.")
    return text, p


def run(question: str, scenario_params, facility: str, product: str, actor: str, history=None):
    repo = get_repo()
    if repo.kind != "local":
        raise service.ApiError(403, "legacy_disabled", "Use the national planner.")
    if repo.get("META", "SNAPSHOT") is None:
        from continuum import workflow
        workflow.reset(repo)
    scen = service.normalize_scenario(scenario_params)
    repo.put({"pk": f"SCEN#{scen['scenarioId']}", "sk": "META",
              "params": {k: scen[k] for k in ("name", "segmentDelays", "closedSegments", "demandOverrides")}})
    ctx = T.begin(repo, actor, scen)
    ref = get_reference()
    officer = ref.officers.get(actor, {})
    context = (f"[Context] Officer: {officer.get('name')} (district {officer.get('district')}). "
               f"Screen shows facility {facility} ({ref.fac[facility]['name']}) and product {product} "
               f"({ref.prod[product]['label']}). Current scenario id: {scen['scenarioId']} "
               f"(Banihal delay {scen['segmentDelays'].get('NH44-BANIHAL', 0)} days, closed segments "
               f"{scen['closedSegments'] or 'none'}, demand overrides {scen['demandOverrides'] or 'none'}). "
               f"Known road segments: {', '.join(ref.seg)}.")
    t0 = time.time()
    fallback = None
    try:
        prompt = context + "\n\nOfficer question: " + question
        if history:
            prompt = "Earlier in this conversation (do not reuse numbers):\n" + "\n".join(
                f"{h['role']}: {h['text'][:300]}" for h in history[-4:]) + "\n\n" + prompt
        ask = {"claude-cli": _ask_claude, "groq": _ask_groq}.get(PROVIDER, _ask_bedrock)
        answer, model_label = ask(prompt, ctx)
    except Exception as e:
        traceback.print_exc()
        answer, plan = _fallback(repo, scen, facility, product, type(e).__name__)
        fallback = {"reason": str(e)[:300]}
        ctx["outputs"].append({k: plan[k] for k in ("needUnits", "unmetDemandUnits", "reserveGapUnits",
                                                    "projectedEndUnits")})
        ctx["outputs"].append([l["units"] for l in plan["proposed"]])
    check = T.verify_numbers(answer, ctx["outputs"])
    return {"answer": answer, "trace": ctx["trace"], "toolCalls": ctx["calls"], "verification": check,
            "model": None if fallback else model_label, "fallback": fallback, "scenarioId": scen["scenarioId"],
            "elapsedMs": int((time.time() - t0) * 1000)}


def handler(event, context=None):
    """Lambda Function URL handler."""
    if os.getenv("AWS_LAMBDA_FUNCTION_NAME") or os.getenv("CONTINUUM_LOCAL") != "1":
        return {"statusCode": 403, "body": json.dumps({"error":"legacy_disabled"})}
    method = ((event.get("requestContext") or {}).get("http") or {}).get("method", "POST")
    cors = {"content-type": "application/json"}
    if method == "OPTIONS":
        return {"statusCode": 204, "headers": cors, "body": ""}
    body = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode()
    b = json.loads(body)
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    actor = headers.get("x-officer") or "officer.anantnag"
    if actor not in get_reference().officers:
        return {"statusCode": 403, "headers": cors, "body": json.dumps({"error": "unknown_actor"})}
    facility, product = b.get("facility", "ANT-A"), b.get("product", "AMX500")
    ref = get_reference()
    if facility not in ref.fac or product not in ref.prod:
        return {"statusCode": 400, "headers": cors, "body": json.dumps(
            {"error": "unknown_scope", "message": f"Unknown facility or product: {facility}, {product}"})}
    try:
        out = run(b.get("question", ""), b.get("scenario"), facility, product, actor, b.get("history"))
        return {"statusCode": 200, "headers": cors, "body": json.dumps(out, default=str)}
    except service.ApiError as e:
        return {"statusCode": e.status, "headers": cors, "body": json.dumps({"error": e.code, "message": e.message})}
