"""Single Lambda behind API Gateway (HTTP API, payload v2).

Identity: in AWS the officer comes from the Cognito JWT claim
(custom:officerId) when a user pool is configured; for the local demo and the
unauthenticated prototype stage it comes from the X-Officer header.
"""
from __future__ import annotations

import base64
import json
import os
import re
import traceback

from continuum import service, workflow
from continuum.reference import get_reference
from continuum.repo import get_repo
from continuum.service import ApiError

DEFAULT_OFFICER = "officer.anantnag"


def _json(status, body):
    return {"statusCode": status, "headers": {"content-type": "application/json",
                                              "access-control-allow-origin": "*"},
            "body": json.dumps(body, default=str)}


def _actor(event):
    claims = (((event.get("requestContext") or {}).get("authorizer") or {}).get("jwt") or {}).get("claims") or {}
    if claims.get("custom:officerId"):
        return claims["custom:officerId"]
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    return headers.get("x-officer") or DEFAULT_OFFICER


def _scenario_from_qs(qs):
    if qs.get("scenario"):
        raw = qs["scenario"]
        if raw.startswith("{") or raw.startswith("%7B"):
            return json.loads(raw)
        try:
            return json.loads(base64.urlsafe_b64decode(raw + "==").decode())
        except Exception:
            return raw
    return "baseline"


ROUTES = []


def route(method, pattern):
    rx = re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", pattern) + "$")

    def deco(fn):
        ROUTES.append((method, rx, fn))
        return fn
    return deco


@route("GET", "/health")
def health(ctx):
    repo = ctx["repo"]
    return {"ok": True, "store": repo.kind, "workflow": workflow.get_orchestrator().kind,
            "snapshotId": service.snapshot_id(repo)}


@route("GET", "/reference")
def reference(ctx):
    ref = get_reference()
    return {"meta": ref.meta, "facilities": ref.facilities, "products": ref.products, "segments": ref.segments,
            "presets": service.PRESETS, "officers": list(ref.officers.values()),
            "shipments": [{"shipmentId": s["shipmentId"], "district": s["district"],
                           "stops": [{k: st[k] for k in ("facilityId", "etaDays", "segments")} for st in s["stops"]]}
                          for s in ref.shipments]}


@route("GET", "/overview")
def overview(ctx):
    qs = ctx["qs"]
    return service.overview(ctx["repo"], _scenario_from_qs(qs), qs.get("product", "AMX500"))


@route("POST", "/evaluate")
def evaluate(ctx):
    b = ctx["body"]
    return service.evaluate(ctx["repo"], b.get("scenario"), b.get("facility", "ANT-A"), b.get("product", "AMX500"))


@route("GET", "/positions/{facility}")
def position(ctx):
    return service.get_position(ctx["repo"], ctx["p"]["facility"], ctx["qs"].get("product", "AMX500"))


@route("GET", "/trace/{segment}")
def trace(ctx):
    return service.trace_impact(ctx["repo"], _scenario_from_qs(ctx["qs"]), ctx["p"]["segment"])


@route("GET", "/lineage")
def lineage(ctx):
    return service.lineage(ctx["repo"], ctx["qs"].get("facility"))


@route("GET", "/thermal")
def thermal(ctx):
    return service.thermal()


@route("GET", "/plans")
def plans(ctx):
    return {"plans": workflow.list_plans(ctx["repo"])}


@route("POST", "/plans")
def create_plan(ctx):
    b = ctx["body"]
    return workflow.create_plan(ctx["repo"], b.get("scenario"), b.get("facility", "ANT-A"),
                                b.get("product", "AMX500"), ctx["actor"], source=b.get("via", "officer"))


@route("GET", "/plans/{planId}")
def get_plan(ctx):
    return workflow.get_plan(ctx["repo"], ctx["p"]["planId"])


@route("POST", "/plans/{planId}/submit")
def submit(ctx):
    b = ctx["body"]
    return workflow.submit_for_review(ctx["repo"], workflow.get_orchestrator(), ctx["p"]["planId"],
                                      b.get("revision"), b.get("planHash"), ctx["actor"])


@route("GET", "/approvals")
def approvals(ctx):
    return {"approvals": workflow.list_approvals(ctx["repo"])}


@route("POST", "/approvals/{approvalId}/decision")
def decision(ctx):
    b = ctx["body"]
    return workflow.decide(ctx["repo"], workflow.get_orchestrator(), ctx["p"]["approvalId"], b.get("decision"),
                           ctx["actor"], b.get("requestId"), b.get("reason"))


@route("GET", "/transfers")
def transfers(ctx):
    return {"transfers": workflow.list_transfers(ctx["repo"])}


@route("POST", "/transfers/{transferId}/dispatch")
def dispatch(ctx):
    return workflow.dispatch(ctx["repo"], ctx["p"]["transferId"], ctx["actor"])


@route("POST", "/transfers/{transferId}/receive")
def receive(ctx):
    b = ctx["body"]
    return workflow.receive(ctx["repo"], ctx["p"]["transferId"], ctx["actor"], b.get("accepted"),
                            b.get("condition", "good"))


@route("GET", "/audit")
def audit(ctx):
    return {"events": ctx["repo"].query("AUDIT", newest_first=True, limit=int(ctx["qs"].get("limit", 60)))}


def handler(event, context=None):
    if os.getenv("AWS_LAMBDA_FUNCTION_NAME") or os.getenv("CONTINUUM_LOCAL") != "1":
        return _json(403, {"error": "legacy_disabled"})
    http = (event.get("requestContext") or {}).get("http") or {}
    method = http.get("method") or event.get("httpMethod") or "GET"
    path = event.get("rawPath") or event.get("path") or "/"
    stage = (event.get("requestContext") or {}).get("stage")
    if stage and stage != "$default" and path.startswith(f"/{stage}"):
        path = path[len(stage) + 1:]
    if method == "OPTIONS":
        return _json(204, {})
    body = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode()
    try:
        body = json.loads(body) if body else {}
    except json.JSONDecodeError:
        return _json(400, {"error": "bad_json"})
    repo = get_repo()
    if repo.kind != "local":
        return _json(403, {"error": "local_only"})
    if repo.get("META", "SNAPSHOT") is None:
        workflow.reset(repo)
    for m, rx, fn in ROUTES:
        hit = rx.match(path)
        if m == method and hit:
            ctx = {"repo": repo, "p": hit.groupdict(), "qs": event.get("queryStringParameters") or {},
                   "body": body, "actor": _actor(event)}
            try:
                return _json(200, fn(ctx))
            except ApiError as e:
                return _json(e.status, {"error": e.code, "message": e.message, **e.extra})
            except Exception as e:  # keep failures visible, never silent
                traceback.print_exc()
                return _json(500, {"error": "internal", "message": str(e)})
    return _json(404, {"error": "no_route", "message": f"{method} {path}"})
