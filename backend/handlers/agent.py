"""Planning agent: Strands Agents SDK + Amazon Bedrock.

Deployed as a Lambda with a Function URL (agent turns can exceed API
Gateway's 30 s limit). If inference fails or times out, the response still
carries the deterministic comparison so the officer can keep working.
"""
from __future__ import annotations

import base64
import json
import os
import time
import traceback

from continuum import service
from continuum.reference import get_reference
from continuum.repo import get_repo
from handlers import agent_tools as T

MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "us.amazon.nova-lite-v1:0")
REGION = os.environ.get("BEDROCK_REGION", os.environ.get("AWS_REGION", "us-east-1"))

SYSTEM_PROMPT = """You are Continuum's planning assistant for a district medical supply officer in Kashmir.
You help decide whether stock will last until the next delivery during winter disruption, and which
authorised nearby facility can cover a gap.

Rules:
- Every quantity you state must come from a tool result in this turn. Never estimate or recall numbers.
- Never rely on earlier chat turns for stock levels; call tools again.
- Typical sequence: resolve_scope -> create_scenario (only if the officer changes assumptions) -> project_stock
  -> plan_transfers -> optionally save_draft_plan when the officer asks for a draft.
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


def _fallback(repo, scen, facility, product, reason):
    p = service.plan_transfers(repo, scen, facility, product)
    lines = "; ".join(f"{l['from']} lot {l['lot']}: {l['units']:,} units" for l in p["proposed"]) or "none needed"
    text = (f"The planning model is unavailable ({reason}). Deterministic result for {p['facilityName']}: "
            f"reserve gap before transfers {p['needUnits']:,.0f} units; proposed transfers: {lines}. "
            f"After transfers: unmet demand {p['unmetDemandUnits']:,.0f}, reserve gap {p['reserveGapUnits']:,.0f}.")
    return text, p


def run(question: str, scenario_params, facility: str, product: str, actor: str, history=None):
    repo = get_repo()
    if repo.get("META", "SNAPSHOT") is None:
        from continuum import workflow
        workflow.reset(repo)
    scen = service.normalize_scenario(scenario_params)
    repo.put({"pk": f"SCEN#{scen['scenarioId']}", "sk": "META",
              "params": {k: scen[k] for k in ("name", "segmentDelays", "closedSegments", "demandOverrides")}})
    ctx = T.begin(repo, actor)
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
        agent = _build_agent()
        prompt = context + "\n\nOfficer question: " + question
        if history:
            prompt = "Earlier in this conversation (do not reuse numbers):\n" + "\n".join(
                f"{h['role']}: {h['text'][:300]}" for h in history[-4:]) + "\n\n" + prompt
        result = agent(prompt)
        answer = str(result).strip()
    except Exception as e:
        traceback.print_exc()
        answer, plan = _fallback(repo, scen, facility, product, type(e).__name__)
        fallback = {"reason": str(e)[:300]}
        ctx["outputs"].append({k: plan[k] for k in ("needUnits", "unmetDemandUnits", "reserveGapUnits",
                                                    "projectedEndUnits")})
        ctx["outputs"].append([l["units"] for l in plan["proposed"]])
    check = T.verify_numbers(answer, ctx["outputs"])
    return {"answer": answer, "trace": ctx["trace"], "toolCalls": ctx["calls"], "verification": check,
            "model": MODEL_ID if not fallback else None, "fallback": fallback, "scenarioId": scen["scenarioId"],
            "elapsedMs": int((time.time() - t0) * 1000)}


def handler(event, context=None):
    """Lambda Function URL handler."""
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
    try:
        out = run(b.get("question", ""), b.get("scenario"), b.get("facility", "ANT-A"), b.get("product", "AMX500"),
                  actor, b.get("history"))
        return {"statusCode": 200, "headers": cors, "body": json.dumps(out, default=str)}
    except service.ApiError as e:
        return {"statusCode": e.status, "headers": cors, "body": json.dumps({"error": e.code, "message": e.message})}
