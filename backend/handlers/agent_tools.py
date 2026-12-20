"""The planning agent's tool catalogue.

These are thin wrappers over the same typed functions the officer interface
uses. The catalogue deliberately has no approval, dispatch or purchasing
tool: the agent can draft, never commit.
"""
from __future__ import annotations

import contextvars
import json
import time

from continuum import service, workflow
from continuum.reference import get_reference
from continuum.service import ApiError

MAX_TOOL_CALLS = 10
_ctx: contextvars.ContextVar[dict] = contextvars.ContextVar("continuum_agent_ctx")


def begin(repo, actor, scenario=None):
    """Start a turn. `scenario` is the one on the officer's screen; what-ifs branch from it."""
    ctx = {"repo": repo, "actor": actor, "scenario": scenario, "trace": [], "calls": 0, "outputs": []}
    _ctx.set(ctx)
    return ctx


def _run(name, args, fn):
    ctx = _ctx.get()
    ctx["calls"] += 1
    t0 = time.time()
    entry = {"tool": name, "input": args}
    if ctx["calls"] > MAX_TOOL_CALLS:
        entry.update(ok=False, error="tool_budget_exhausted", ms=0)
        ctx["trace"].append(entry)
        return {"error": "Tool budget for this turn is exhausted. Answer with what you have and say what is missing."}
    attempts = 0
    while True:
        attempts += 1
        try:
            out = fn()
            entry.update(ok=True, ms=int((time.time() - t0) * 1000), output=out, attempts=attempts)
            ctx["trace"].append(entry)
            ctx["outputs"].append(out)
            return out
        except ApiError as e:
            entry.update(ok=False, error=e.code, message=e.message, ms=int((time.time() - t0) * 1000))
            ctx["trace"].append(entry)
            return {"error": e.code, "message": e.message}
        except Exception as e:  # transient read failure: two retries, then show it
            if attempts <= 2:
                time.sleep(0.2 * attempts)
                continue
            entry.update(ok=False, error="tool_failed", message=str(e), ms=int((time.time() - t0) * 1000))
            ctx["trace"].append(entry)
            return {"error": "tool_failed", "message": str(e)}


def _scenario(scenario_id):
    if scenario_id in service.PRESETS:
        return service.normalize_scenario(scenario_id)
    item = _ctx.get()["repo"].get(f"SCEN#{scenario_id}", "META")
    if not item:
        raise ApiError(404, "unknown_scenario", f"Scenario {scenario_id} does not exist. Call create_scenario first.")
    return service.normalize_scenario(item["params"])


def _scope_check(facility_id):
    ref = get_reference()
    officer = ref.officers[_ctx.get()["actor"]]
    if facility_id not in ref.fac:
        raise ApiError(404, "unknown_facility", f"Unknown facility {facility_id}")
    if ref.fac[facility_id]["district"] not in (officer["district"], None) and ref.fac[facility_id]["type"] == "hospital":
        raise ApiError(403, "out_of_scope", f"{facility_id} is outside the officer's district")


def _stock_verdict(proj):
    """The conclusion in words, so the model repeats it instead of inferring one from the figures."""
    if proj["deliveryDays"] is None:
        return "NO DELIVERY: no scheduled delivery can arrive in the planning period on these routes."
    if proj["demandGap"] > 0:
        return (f"NOT COVERED: current stock runs out {proj['hoursShortBeforeDelivery']:g} hours before the delivery; "
                f"{proj['demandGap']:g} units of demand would go unmet without a transfer.")
    if proj["reserveGap"] > 0:
        return f"RESERVE AT RISK: demand is covered, but the safety reserve is short by {proj['reserveGap']:g} units."
    return "COVERED: current stock lasts until the delivery and keeps the safety reserve."


def _plan_verdict(p):
    if not p["needUnits"]:
        return "NO TRANSFER NEEDED."
    if p["unmetDemandUnits"] > 0:
        return f"STILL NOT COVERED: even with these transfers, {p['unmetDemandUnits']:g} units of demand go unmet."
    if p["reserveGapUnits"] > 0:
        return (f"DEMAND COVERED, RESERVE SHORT: with these transfers no demand goes unmet, but the safety reserve "
                f"is still short by {p['reserveGapUnits']:g} units.")
    return "COVERED ONLY IF TRANSFERS ARE APPROVED: they meet demand and keep the safety reserve, with no new order."


# ---------------------------------------------------------------- tool bodies
def resolve_scope(facility: str, product: str) -> dict:
    """Resolve a facility name and product name to IDs within the officer's district.

    Args:
        facility: Facility name or ID as the officer said it, e.g. "Hospital A" or "Kokernag".
        product: Product name or ID, e.g. "amoxicillin", "Product P" or "AMX500".
    """
    def body():
        ref = get_reference()
        officer = ref.officers[_ctx.get()["actor"]]
        facs = [f for f in ref.resolve_facility(facility) if f["district"] == officer["district"]]
        prods = ref.resolve_product(product)
        out = {"district": officer["district"], "officer": officer["name"],
               "facilities": [{"facilityId": f["facilityId"], "name": f["name"]} for f in facs[:5]],
               "products": [{"productId": p["productId"], "label": p["label"]} for p in prods[:5]]}
        if len(facs) != 1 or len(prods) != 1:
            out["clarificationNeeded"] = True
        return out
    return _run("resolve_scope", {"facility": facility, "product": product}, body)


def create_scenario(banihal_delay_days: int = 0, closed_segments: list[str] | None = None,
                    facility_id: str = "", product_id: str = "", daily_use: float = 0,
                    reopen_segments: list[str] | None = None) -> dict:
    """Branch a what-if from the scenario on the officer's screen. Everything not changed here (delays, closed
    roads, demand) is kept. For usual conditions, use scenario_id "baseline" instead of creating a scenario.
    Live stock is untouched.

    Args:
        banihal_delay_days: New delay in days on the NH-44 Banihal segment. 0 keeps the current delay, -1 removes it.
        closed_segments: Road segment IDs to close in addition to those already closed, e.g. ["LIDDER"].
        facility_id: Facility whose daily use is overridden (optional).
        product_id: Product whose daily use is overridden (optional).
        daily_use: New daily use in units (optional, 0 keeps the current value).
        reopen_segments: Road segment IDs to reopen (optional).
    """
    args = {"banihal_delay_days": banihal_delay_days, "closed_segments": closed_segments or [],
            "facility_id": facility_id, "product_id": product_id, "daily_use": daily_use,
            "reopen_segments": reopen_segments or []}

    def body():
        base = service.normalize_scenario(_ctx.get().get("scenario"))
        delays, delay = dict(base["segmentDelays"]), int(banihal_delay_days or 0)
        if delay:
            delays["NH44-BANIHAL"] = max(0, delay)
        closed = (set(base["closedSegments"]) | set(closed_segments or [])) - set(reopen_segments or [])
        params = {"name": "Agent scenario", "segmentDelays": delays, "closedSegments": sorted(closed),
                  "demandOverrides": dict(base["demandOverrides"])}
        if facility_id and product_id and daily_use:
            params["demandOverrides"][f"{facility_id}|{product_id}"] = float(daily_use)
        scen = service.normalize_scenario(params)
        _ctx.get()["repo"].put({"pk": f"SCEN#{scen['scenarioId']}", "sk": "META", "params": params,
                                "createdBy": _ctx.get()["actor"], "createdAt": workflow.now_iso()})
        return {"scenarioId": scen["scenarioId"], "basedOn": base["scenarioId"], "segmentDelays": scen["segmentDelays"],
                "closedSegments": scen["closedSegments"], "demandOverrides": scen["demandOverrides"],
                "snapshotId": service.snapshot_id(_ctx.get()["repo"])}
    return _run("create_scenario", args, body)


def project_stock(scenario_id: str, facility_id: str, product_id: str) -> dict:
    """Project usable stock to the next delivery: shortfall time, demand gap and reserve gap.

    Args:
        scenario_id: Scenario ID from the context or from create_scenario.
        facility_id: Facility ID, e.g. "ANT-A".
        product_id: Product ID, e.g. "AMX500".
    """
    def body():
        _scope_check(facility_id)
        scen = _scenario(scenario_id)
        proj, fc, dl, lots = service._project(facility_id, product_id, scen, repo=_ctx.get()["repo"],
                                              with_series=False)
        return {"scenarioId": scen["scenarioId"], "facility": facility_id, "product": product_id,
                "verdict": _stock_verdict(proj), "usableUnits": proj["usable"], "dailyUse": round(fc["dailyUse"], 1),
                "forecastMethod": fc["method"], "deliveryInDays": proj["deliveryDays"],
                "coverDays": proj["coverDays"], "demandBeforeDelivery": proj["demandBeforeDelivery"],
                "reserve": proj["reserve"], "firstBelowReserveDay": proj["firstBelowReserveDays"],
                "firstShortfallDay": proj["firstShortfallDays"],
                "hoursShortBeforeDelivery": proj["hoursShortBeforeDelivery"],
                "demandGapUnits": proj["demandGap"], "reserveGapUnits": proj["reserveGap"],
                "inputIds": [fc["inputId"]] + [f"stock-{facility_id}-{l['lotId']}-v{l['version']}" for l in lots],
                "modelVersion": fc["modelVersion"]}
    return _run("project_stock", {"scenario_id": scenario_id, "facility_id": facility_id,
                                  "product_id": product_id}, body)


def plan_transfers(scenario_id: str, facility_id: str, product_id: str) -> dict:
    """Rank authorised sources and allocate transfers to close the reserve gap. Returns exclusions too.

    Args:
        scenario_id: Scenario ID from the context or from create_scenario.
        facility_id: Destination facility ID, e.g. "ANT-A".
        product_id: Product ID, e.g. "AMX500".
    """
    def body():
        _scope_check(facility_id)
        scen = _scenario(scenario_id)
        p = service.plan_transfers(_ctx.get()["repo"], scen, facility_id, product_id)
        return {"scenarioId": p["scenarioId"], "snapshotId": p["snapshotId"], "facility": facility_id,
                "product": product_id, "unit": "each", "verdict": _plan_verdict(p),
                "dailyUse": round(p["before"]["dailyUse"], 1), "safetyReserveUnits": p["before"]["reserve"],
                "deliveryInDays": p["before"]["deliveryDays"],
                "neededUnits": p["needUnits"], "demandGapBefore": p["demandGapUnits"],
                "proposed": [{"from": l["from"], "lot": l["lot"], "units": l["units"],
                              "travelMinutes": l["travelMinutes"]} for l in p["proposed"]],
                "excluded": [{"from": e["from"], "reason": e["reason"], **({"detail": e["detail"]} if e.get("detail") else {})}
                             for e in p["excluded"]],
                "projectedEndUnits": p["projectedEndUnits"], "unmetDemandUnits": p["unmetDemandUnits"],
                "reserveGapUnits": p["reserveGapUnits"],
                "requisition": p["requisition"] and {k: p["requisition"][k] for k in
                                                     ("units", "earliestArrivalDays", "afterReserveDeadline")},
                "evidence": p["evidence"], "state": "PROPOSAL (not saved)"}
    return _run("plan_transfers", {"scenario_id": scenario_id, "facility_id": facility_id,
                                   "product_id": product_id}, body)


def trace_impact(scenario_id: str, segment_id: str) -> dict:
    """Follow a road segment to shipments, receiving facilities and products at risk.

    Args:
        scenario_id: Scenario ID from the context or from create_scenario.
        segment_id: Road segment ID, e.g. "NH44-BANIHAL" or "LIDDER".
    """
    def body():
        r = service.trace_impact(_ctx.get()["repo"], _scenario(scenario_id), segment_id)

        # Each facility once, with its three most serious products, keeps the reply small for the model.
        facilities, shipments = {}, []
        for sh in r["shipments"]:
            for rc in sh["recipients"]:
                ranked = sorted(rc["atRiskProducts"], key=lambda x: (x["status"] != "critical", -x["demandGap"],
                                                                     -x["reserveGap"]))
                facilities[rc["facilityId"]] = {"name": rc["name"], "atRisk": ranked[:3],
                                                "moreAtRiskProducts": max(0, len(ranked) - 3)}
            shipments.append({**{k: v for k, v in sh.items() if k != "recipients"},
                              "facilities": [rc["facilityId"] for rc in sh["recipients"]]})
        return {"segment": r["segment"]["name"], "shipments": shipments, "facilities": facilities,
                "warnings": r["warnings"]}
    return _run("trace_impact", {"scenario_id": scenario_id, "segment_id": segment_id}, body)


def get_position(facility_id: str, product_id: str) -> dict:
    """Current lots, on-hand units, reservations and holds for one facility and product.

    Args:
        facility_id: Facility ID, e.g. "ANT-B".
        product_id: Product ID, e.g. "AMX500".
    """
    def body():
        _scope_check(facility_id)
        return service.get_position(_ctx.get()["repo"], facility_id, product_id)
    return _run("get_position", {"facility_id": facility_id, "product_id": product_id}, body)


def save_draft_plan(scenario_id: str, facility_id: str, product_id: str) -> dict:
    """Save the current proposal as a DRAFT for the officer to inspect. Does not reserve stock.

    Args:
        scenario_id: Scenario ID the proposal was calculated under.
        facility_id: Destination facility ID.
        product_id: Product ID.
    """
    def body():
        _scope_check(facility_id)
        scen = _scenario(scenario_id)
        item = workflow.create_plan(_ctx.get()["repo"], {k: scen[k] for k in
                                                         ("name", "segmentDelays", "closedSegments",
                                                          "demandOverrides")},
                                    facility_id, product_id, _ctx.get()["actor"], source="agent")
        return {"planId": item["planId"], "revision": item["revision"], "state": item["state"],
                "proposedUnits": sum(l["units"] for l in item["proposed"]),
                "note": "Draft saved. Only the officer can submit it for review."}
    return _run("save_draft_plan", {"scenario_id": scenario_id, "facility_id": facility_id,
                                    "product_id": product_id}, body)


TOOLS = [resolve_scope, create_scenario, project_stock, plan_transfers, trace_impact, get_position, save_draft_plan]
TOOL_NAMES = [t.__name__ for t in TOOLS]

# ------------------------------------------------- tool calls from another process
# Claude Code (headless) reaches these tools through the MCP bridge in mcp_server.py,
# which forwards each call here, so the trace, the tool budget and the store stay in
# the process that answers the officer.
_BY_NAME = {t.__name__: t for t in TOOLS}
_RUNS: dict[str, dict] = {}


def open_run(ctx: dict) -> str:
    import secrets
    run_id = secrets.token_urlsafe(18)
    _RUNS[run_id] = ctx
    return run_id


def close_run(run_id: str) -> None:
    _RUNS.pop(run_id, None)


def call_tool(run_id: str, name: str, args: dict):
    ctx = _RUNS.get(run_id)
    if ctx is None:
        raise PermissionError("unknown or finished run")
    fn = _BY_NAME.get(name)
    if fn is None:
        return {"error": "unknown_tool", "message": f"No tool named {name}"}
    _ctx.set(ctx)
    try:
        return fn(**args)
    except TypeError as e:  # wrong or missing arguments from the model
        return {"error": "bad_arguments", "message": str(e)}


def numbers_in(obj, acc=None):
    acc = set() if acc is None else acc
    if isinstance(obj, dict):
        for v in obj.values():
            numbers_in(v, acc)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            numbers_in(v, acc)
    elif isinstance(obj, bool):
        pass
    elif isinstance(obj, (int, float)):
        acc.add(round(float(obj), 2))
        acc.add(float(round(obj)))
    elif isinstance(obj, str):
        import re
        for m in re.findall(r"\d+(?:\.\d+)?", obj):
            acc.add(round(float(m), 2))
    return acc


def verify_numbers(text: str, outputs: list) -> dict:
    """Every quantity the model states must appear in a tool output."""
    import re
    # models group thousands with thin or no-break spaces ("1 200") and write no-break hyphens
    text = re.sub(r"(?<![\w.-])\d{1,3}(?:[\u00a0\u2007\u2009\u202f]\d{3})+(?!\d)",
                  lambda m: re.sub(r"\D", "", m.group(0)), text.replace("\u2011", "-"))
    known = numbers_in(outputs)
    known |= {round(k * 24, 2) for k in list(known)}  # days expressed as hours
    found, unverified = [], []
    for m in re.finditer(r"(?<![\w.-])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?", text):
        raw = m.group(0)
        val = float(raw.replace(",", ""))
        if val <= 31 and "." not in raw:  # small counts, days and dates are not quantities
            continue
        found.append(raw)
        if round(val, 2) not in known and float(round(val)) not in known:
            unverified.append(raw)
    return {"checked": len(found), "unverified": sorted(set(unverified))}
