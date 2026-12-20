"""From a draft to an approved transfer.

Only this module changes inventory. A plan is a proposal; reservation happens
in one conditional transaction after a named officer approves the exact
revision. Approval, dispatch and purchasing are not in the agent's tools.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import time
import uuid

from . import service
from .reference import get_reference
from .repo import ConflictError
from .service import ApiError

TERMINAL = {"RESERVED", "REJECTED", "CONFLICT", "EXPIRED", "CANCELLED"}


def now_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def short_id(prefix):
    return f"{prefix}-{uuid.uuid4().hex}"


def officer(actor: str) -> dict:
    o = get_reference().officers.get(actor)
    if not o:
        raise ApiError(403, "unknown_actor", "Unknown officer identity")
    return o


def require_scope(actor: str, facility: str, roles=("officer", "planner")) -> dict:
    o = officer(actor)
    f = get_reference().fac[facility]
    if o["role"] not in roles:
        raise ApiError(403, "forbidden_role", f"Role {o['role']} cannot perform this action")
    if f["district"] != o["district"]:
        raise ApiError(403, "forbidden_district", f"{o['name']} cannot act on {f['name']} ({f['districtName']})")
    return o


def audit(type_, actor, detail, services=()):
    t = now_iso()
    return {"put": {"pk": "AUDIT", "sk": f"{t}#{uuid.uuid4().hex[:6]}", "time": t, "type": type_, "actor": actor,
                    "detail": detail, "services": list(services)}}


def _strip(approval):
    if approval:
        approval = {k: v for k, v in approval.items() if k != "taskToken"}
    return approval


# ------------------------------------------------------------------ plans
def latest_revision(repo, plan_id):
    revs = repo.query(f"PLAN#{plan_id}", "REV#")
    if not revs:
        raise ApiError(404, "not_found", "Unknown plan")
    return revs[-1]


def _plan_item(plan_id, revision, plan, scen, actor, source):
    return {"pk": f"PLAN#{plan_id}", "sk": f"REV#{revision:03d}", "planId": plan_id, "revision": revision,
            "state": "DRAFT", "createdBy": actor, "createdVia": source, "createdAt": now_iso(),
            "scenarioParams": {k: scen[k] for k in ("name", "segmentDelays", "closedSegments", "demandOverrides")},
            **{k: v for k, v in plan.items() if k != "state"}}


def _index(plan_item):
    return {"pk": "IDX#PLAN", "sk": plan_item["planId"], "planId": plan_item["planId"],
            "revision": plan_item["revision"], "state": plan_item["state"], "facility": plan_item["facility"],
            "facilityName": plan_item["facilityName"], "product": plan_item["product"],
            "scenarioId": plan_item["scenarioId"], "createdAt": plan_item["createdAt"],
            "createdBy": plan_item["createdBy"], "planHash": plan_item["planHash"],
            "proposedUnits": sum(l["units"] for l in plan_item["proposed"]),
            "requisitionUnits": (plan_item.get("requisition") or {}).get("units", 0)}


def create_plan(repo, params, facility, product, actor, source="officer"):
    require_scope(actor, facility)
    scen = service.normalize_scenario(params)
    plan = service.plan_transfers(repo, scen, facility, product)
    plan_id = short_id("plan")
    item = _plan_item(plan_id, 1, plan, scen, actor, source)
    repo.transact([{"put": item, "ifNotExists": True}, {"put": _index(item)},
                   audit("PLAN_DRAFTED", actor, {"planId": plan_id, "revision": 1, "facility": facility,
                                                 "product": product, "scenarioId": scen["scenarioId"],
                                                 "via": source}, ["Lambda", "DynamoDB"])])
    return item


def list_plans(repo):
    return sorted(repo.query("IDX#PLAN"), key=lambda r: r["createdAt"], reverse=True)


def get_plan(repo, plan_id):
    revs = repo.query(f"PLAN#{plan_id}", "REV#")
    if not revs:
        raise ApiError(404, "not_found", "Unknown plan")
    return {"latest": revs[-1], "revisions": [{k: r[k] for k in ("revision", "state", "planHash", "createdAt")}
                                               for r in revs]}


def submit_for_review(repo, orch, plan_id, revision, plan_hash, actor):
    plan = latest_revision(repo, plan_id)
    require_scope(actor, plan["facility"])
    if int(revision) != plan["revision"] or plan_hash != plan["planHash"]:
        raise ApiError(409, "stale_proposal", "This is not the latest revision of the plan.",
                       {"latestRevision": plan["revision"], "latestHash": plan["planHash"]})
    if plan["state"] != "DRAFT":
        raise ApiError(409, "wrong_state", f"Plan is {plan['state']}, not DRAFT.")
    scen = service.normalize_scenario(plan["scenarioParams"])
    fresh = service.plan_transfers(repo, scen, plan["facility"], plan["product"])
    if fresh["planHash"] != plan["planHash"]:
        new = _plan_item(plan_id, plan["revision"] + 1, fresh, scen, actor, "recalculated")
        repo.transact([
            {"update": (plan["pk"], plan["sk"]), "expect": {"state": "DRAFT"}, "set": {"state": "SUPERSEDED"}},
            {"put": new, "ifNotExists": True}, {"put": _index(new)},
            audit("PLAN_SUPERSEDED", actor, {"planId": plan_id, "from": plan["revision"], "to": new["revision"],
                                             "reason": "inputs changed since the draft"}, ["DynamoDB"])])
        raise ApiError(409, "stale_proposal", "Inputs changed since this draft. A new revision was calculated.",
                       {"latestRevision": new["revision"], "latestHash": new["planHash"]})
    approval_id = short_id("apv")
    approval = {"pk": f"APPROVAL#{approval_id}", "sk": "META", "approvalId": approval_id, "planId": plan_id,
                "revision": plan["revision"], "planHash": plan["planHash"], "state": "IN_REVIEW",
                "submittedBy": actor, "submittedAt": now_iso(), "facility": plan["facility"],
                "facilityName": plan["facilityName"], "product": plan["product"],
                "proposed": plan["proposed"], "requisition": plan.get("requisition")}
    idx = _index({**plan, "state": "IN_REVIEW"})
    idx["approvalId"] = approval_id
    repo.transact([
        {"update": (plan["pk"], plan["sk"]), "expect": {"state": "DRAFT"},
         "set": {"state": "IN_REVIEW", "approvalId": approval_id}},
        {"put": approval, "ifNotExists": True}, {"put": idx},
        audit("SUBMITTED_FOR_REVIEW", actor, {"planId": plan_id, "revision": plan["revision"],
                                              "approvalId": approval_id}, ["API Gateway", "Lambda", "DynamoDB"])])
    orch.start(repo, approval)
    return _strip(repo.get(approval["pk"], "META"))


def list_approvals(repo):
    out = []
    for idx in list_plans(repo):
        if idx.get("approvalId"):
            a = repo.get(f"APPROVAL#{idx['approvalId']}", "META")
            if a:
                out.append(_strip(a))
    return out


def get_approval(repo, approval_id):
    a = repo.get(f"APPROVAL#{approval_id}", "META")
    if not a:
        raise ApiError(404, "not_found", "Unknown approval")
    return a


def decide(repo, orch, approval_id, decision, actor, request_id, reason=None):
    if decision not in ("approve", "reject"):
        raise ApiError(400, "bad_decision", "decision must be approve or reject")
    if not request_id:
        raise ApiError(400, "missing_request_id", "A durable request ID is required")
    a = get_approval(repo, approval_id)
    o = require_scope(actor, a["facility"], roles=("officer",))
    prior = repo.get(f"REQ#{request_id}", "META")
    if prior:
        if (prior["actor"], prior["approvalId"], prior["decision"], prior.get("reason")) != (
                actor, approval_id, decision, reason):
            raise ApiError(409, "request_mismatch", "This request ID is bound to another decision.")
        if a["state"] in ("APPROVED", "REJECTING"):
            orch.resume(repo, a)
        a = _strip(get_approval(repo, prior["approvalId"]))
        repo.put(audit("REQUEST_REPLAYED", actor, {"requestId": request_id, "approvalId": prior["approvalId"],
                                                   "transferIds": a.get("transferIds", [])}, ["DynamoDB"])["put"])
        return {"replayed": True, "approval": a, "transfers": _transfers(repo, a.get("transferIds", []))}
    if a["submittedBy"] == actor and (repo.kind == "dynamodb" and os.getenv("AWS_LAMBDA_FUNCTION_NAME")
                                      or os.environ.get("ENFORCE_SOD") == "1"):
        raise ApiError(403, "separation_of_duties", "The submitter cannot approve the same plan.")
    if a["state"] != "IN_REVIEW":
        raise ApiError(409, "already_decided", f"Approval is {a['state']}.")
    try:
        repo.transact([
            {"put": {"pk": f"REQ#{request_id}", "sk": "META", "requestId": request_id, "approvalId": approval_id,
                     "decision": decision, "actor": actor, "reason": reason, "createdAt": now_iso()}, "ifNotExists": True},
            {"update": (a["pk"], "META"), "expect": {"state": "IN_REVIEW"},
             "set": {"state": "APPROVED" if decision == "approve" else "REJECTING", "decision": decision,
                     "decidedBy": actor, "decidedByName": o["name"], "decidedAt": now_iso(),
                     "reason": reason, "requestId": request_id}},
            audit("DECISION_RECORDED", actor, {"approvalId": approval_id, "decision": decision,
                                               "requestId": request_id, "reason": reason},
                  ["Cognito identity" if os.environ.get("USER_POOL_ID") else "Officer header", "DynamoDB"])])
    except ConflictError:
        return decide(repo, orch, approval_id, decision, actor, request_id, reason)
    orch.resume(repo, get_approval(repo, approval_id))
    a = _strip(get_approval(repo, approval_id))
    return {"replayed": False, "approval": a, "transfers": _transfers(repo, a.get("transferIds", []))}


def _transfers(repo, ids):
    return [t for t in (repo.get(f"TRANSFER#{i}", "META") for i in ids) if t]


# ------------------------------------------------------------------ reservation (execution role)
def reserve(repo, approval_id, executor="workflow"):
    """Recheck inventory and reserve atomically. Called by the Step Functions task."""
    a = get_approval(repo, approval_id)
    plan = repo.get(f"PLAN#{a['planId']}", f"REV#{a['revision']:03d}")
    if a["state"] in TERMINAL:
        return {"status": a["state"], "transferIds": a.get("transferIds", [])}
    if a.get("decision") == "reject":
        repo.transact([
            {"update": (a["pk"], "META"), "set": {"state": "REJECTED"}},
            {"update": (plan["pk"], plan["sk"]), "set": {"state": "REJECTED"}},
            {"update": ("IDX#PLAN", plan["planId"]), "set": {"state": "REJECTED"}},
            audit("PLAN_REJECTED", a.get("decidedBy"), {"approvalId": approval_id}, ["Step Functions"])])
        return {"status": "REJECTED", "transferIds": []}
    ref = get_reference()
    ops, transfer_ids = [], []
    for line in plan["proposed"]:
        tid = short_id("trf")
        transfer_ids.append(tid)
        ops.append({"update": (f"FAC#{line['from']}", f"POS#{plan['product']}#{line['lot']}"),
                    "expect": {"version": line["lotVersion"]}, "atLeast": {"available": line["units"]},
                    "add": {"reserved": line["units"], "available": -line["units"], "version": 1}})
        ops.append({"put": {"pk": f"TRANSFER#{tid}", "sk": "META", "transferId": tid, "state": "RESERVED",
                            "from": line["from"], "fromName": ref.fac[line["from"]]["name"],
                            "to": plan["facility"], "toName": plan["facilityName"], "product": plan["product"],
                            "lot": line["lot"], "expiry": line["expiry"], "units": line["units"],
                            "planId": plan["planId"], "revision": plan["revision"], "approvalId": approval_id,
                            "requestId": a.get("requestId"), "approvedBy": a.get("decidedBy"),
                            "reservedAt": now_iso(), "arrivalDays": line["arrivalDays"]}, "ifNotExists": True})
        ops.append({"put": {"pk": f"INBOUND#{plan['facility']}#{plan['product']}", "sk": tid,
                            "transferId": tid, "units": line["units"], "state": "RESERVED",
                            "arrivalDays": line["arrivalDays"]}, "ifNotExists": True})
        ops.append({"put": {"pk": "IDX#TRANSFER", "sk": tid, "transferId": tid, "state": "RESERVED",
                            "planId": plan["planId"], "createdAt": now_iso()}})
    req = plan.get("requisition")
    if req:
        req = {**req, "state": "APPROVED_SIMULATED"}
    ops += [
        {"update": (a["pk"], "META"), "expect": {"state": "APPROVED"},
         "set": {"state": "RESERVED", "transferIds": transfer_ids, "reservedAt": now_iso()}},
        {"update": (plan["pk"], plan["sk"]), "expect": {"state": "IN_REVIEW"},
         "set": {"state": "RESERVED", "transferIds": transfer_ids, "requisition": req}},
        {"update": ("IDX#PLAN", plan["planId"]), "set": {"state": "RESERVED"}},
        {"update": (f"REQ#{a['requestId']}", "META"), "set": {"transferIds": transfer_ids, "result": "RESERVED"}},
        {"update": ("META", "SNAPSHOT"), "add": {"counter": 1}},
        audit("STOCK_RESERVED", executor, {"approvalId": approval_id, "planId": plan["planId"],
                                           "transferIds": transfer_ids,
                                           "lines": [{k: l[k] for k in ("from", "lot", "units")}
                                                     for l in plan["proposed"]],
                                           "requisitionUnits": (req or {}).get("units", 0)},
              ["Step Functions", "Lambda", "DynamoDB TransactWriteItems"]),
    ]
    if len(ops) > 100:
        raise ApiError(422, "plan_too_large", "Too many lines for an atomic reservation.")
    try:
        repo.transact(ops)
    except ConflictError as e:
        current = get_approval(repo, approval_id)
        if current["state"] in TERMINAL:
            return {"status": current["state"], "transferIds": current.get("transferIds", [])}
        bad = plan["proposed"][e.index // 4] if e.index < 4 * len(plan["proposed"]) else None
        repo.transact([
            {"update": (a["pk"], "META"), "expect": {"state": "APPROVED"}, "set": {"state": "CONFLICT", "conflict": {
                "line": bad and {k: bad[k] for k in ("from", "lot", "units", "lotVersion")},
                "message": "Stock changed since the plan was drafted. Recalculate and resubmit."}}},
            {"update": (plan["pk"], plan["sk"]), "set": {"state": "CONFLICT"}},
            {"update": ("IDX#PLAN", plan["planId"]), "set": {"state": "CONFLICT"}},
            {"update": (f"REQ#{a['requestId']}", "META"), "set": {"result": "CONFLICT"}},
            audit("RESERVATION_CONFLICT", executor, {"approvalId": approval_id, "planId": plan["planId"],
                                                     "line": bad and bad["from"] + "/" + bad["lot"],
                                                     "dynamodb": e.reasons}, ["DynamoDB TransactWriteItems"])])
        return {"status": "CONFLICT", "transferIds": []}
    return {"status": "RESERVED", "transferIds": transfer_ids, "planId": plan["planId"],
            "facility": plan["facility"], "product": plan["product"]}


# ------------------------------------------------------------------ dispatch / receipt
def list_transfers(repo):
    out = [repo.get(f"TRANSFER#{r['transferId']}", "META") for r in repo.query("IDX#TRANSFER")]
    return sorted([t for t in out if t], key=lambda t: t["reservedAt"], reverse=True)


def dispatch(repo, transfer_id, actor):
    t = repo.get(f"TRANSFER#{transfer_id}", "META")
    if not t:
        raise ApiError(404, "not_found", "Unknown transfer")
    require_scope(actor, t["to"])
    try:
        repo.transact([
            {"update": (f"FAC#{t['from']}", f"POS#{t['product']}#{t['lot']}"), "atLeast": {"reserved": t["units"]},
             "add": {"onHand": -t["units"], "reserved": -t["units"], "version": 1}},
            {"update": (t["pk"], "META"), "expect": {"state": "RESERVED"},
             "set": {"state": "DISPATCHED", "inTransitUnits": t["units"], "dispatchedAt": now_iso()}},
            {"update": ("IDX#TRANSFER", transfer_id), "set": {"state": "DISPATCHED"}},
            {"update": (f"INBOUND#{t['to']}#{t['product']}", transfer_id), "set": {"state": "DISPATCHED"}},
            {"update": ("META", "SNAPSHOT"), "add": {"counter": 1}},
            audit("DISPATCHED", actor, {"transferId": transfer_id, "units": t["units"], "from": t["from"]},
                  ["DynamoDB TransactWriteItems"])])
    except ConflictError:
        raise ApiError(409, "wrong_state", f"Transfer is {t['state']}, cannot dispatch.")
    return repo.get(t["pk"], "META")


def receive(repo, transfer_id, actor, accepted=None, condition="good"):
    t = repo.get(f"TRANSFER#{transfer_id}", "META")
    if not t:
        raise ApiError(404, "not_found", "Unknown transfer")
    require_scope(actor, t["to"])
    acc = t["units"] if accepted is None else int(accepted)
    if acc < 0 or acc > t["units"]:
        raise ApiError(400, "bad_quantity", "Accepted units must be between 0 and the dispatched quantity")
    pk, sk = f"FAC#{t['to']}", f"POS#{t['product']}#{t['lot']}"
    old = repo.get(pk, sk)
    if old and old["expiry"] != t["expiry"]:
        raise ApiError(409, "batch_mismatch", "Conflicting batch expiry requires review.")
    usable = acc if condition == "good" else 0
    movement = {"add": {"onHand": acc, "available": usable, "reserved": 0, "held": acc-usable, "version": 1},
                "set": {"facilityId": t["to"], "productId": t["product"], "lotId": t["lot"], "expiry": t["expiry"],
                        "gsi1pk": f"PROD#{t['product']}", "gsi1sk": f"FAC#{t['to']}#{t['lot']}",
                        "sourceEvents": (old or {}).get("sourceEvents", []) + [f"transfer-{transfer_id}"]}}
    if usable != acc:
        movement["set"]["holdReason"] = condition
    credit = ({"update": (pk, sk), "expect": {"version": old["version"]}, **movement} if old else
              {"put": {"pk": pk, "sk": sk, **movement["add"], **movement["set"]}, "ifNotExists": True})
    try:
        repo.transact([
            credit,
            {"update": (f"INBOUND#{t['to']}#{t['product']}", transfer_id), "set": {"state": "RECEIVED"}},
            {"update": (t["pk"], "META"), "expect": {"state": "DISPATCHED"},
             "set": {"state": "RECEIVED", "inTransitUnits": 0, "receivedUnits": acc, "condition": condition,
                     "discrepancyUnits": t["units"] - acc, "receivedAt": now_iso()}},
            {"update": ("IDX#TRANSFER", transfer_id), "set": {"state": "RECEIVED"}},
            {"update": ("META", "SNAPSHOT"), "add": {"counter": 1}},
            audit("RECEIVED", actor, {"transferId": transfer_id, "accepted": acc,
                                      "discrepancy": t["units"] - acc}, ["DynamoDB TransactWriteItems"])])
    except ConflictError:
        raise ApiError(409, "wrong_state", f"Transfer is {t['state']}, cannot receive.")
    return repo.get(t["pk"], "META")


# ------------------------------------------------------------------ orchestrators
class LocalOrchestrator:
    kind = "local"

    def start(self, repo, approval):
        pass

    def resume(self, repo, approval):
        reserve(repo, approval["approvalId"], executor="local-workflow")


class StepFunctionsOrchestrator:
    """Standard workflow with a callback: the token never leaves the server."""
    kind = "stepfunctions"

    def __init__(self, arn):
        import boto3
        self.arn = arn
        self.sfn = boto3.client("stepfunctions")

    def start(self, repo, approval):
        ex = self.sfn.start_execution(stateMachineArn=self.arn, name=approval["approvalId"],
                                      input=json.dumps({"approvalId": approval["approvalId"]}))
        repo.transact([{"update": (approval["pk"], "META"), "set": {"executionArn": ex["executionArn"]}}])
        deadline = time.time() + 8
        while time.time() < deadline:
            if (repo.get(approval["pk"], "META") or {}).get("taskToken"):
                return
            time.sleep(0.3)

    def resume(self, repo, approval):
        token = approval.get("taskToken")
        if not token:
            raise ApiError(503, "workflow_not_ready", "Review step has not registered yet; retry in a moment.")
        self.sfn.send_task_success(taskToken=token, output=json.dumps(
            {"approvalId": approval["approvalId"], "decision": approval["decision"]}))
        deadline = time.time() + 12
        while time.time() < deadline:
            if (repo.get(approval["pk"], "META") or {}).get("state") in TERMINAL:
                return
            time.sleep(0.4)


def get_orchestrator():
    arn = os.environ.get("STATE_MACHINE_ARN")
    return StepFunctionsOrchestrator(arn) if arn else LocalOrchestrator()


def reset(repo):
    repo.reset(service.seed_items())
    repo.put(audit("DEMO_RESET", "system", {"note": "Synthetic network reloaded from fixtures"},
                   ["Lambda", "DynamoDB"])["put"])
