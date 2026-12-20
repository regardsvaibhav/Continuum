"""Authenticated India workspace API. The local role picker is never enabled in Lambda."""

import base64
import json
import logging
import os
import re

from continuum import national as ops, ontology, synthetic as net, compact
from continuum.agent_graph import visible_disruptions
from continuum.repo import get_repo, ConflictError
from continuum.service import ApiError
from continuum.workflow import now_iso


def identity(repo, event):
    if (
        repo.kind == "local"
        and os.getenv("CONTINUUM_LOCAL") == "1"
        and not os.getenv("AWS_LAMBDA_FUNCTION_NAME")
    ):
        headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
        role = headers.get("x-officer", "planner")
        ops.require(role in ontology.ACTIONS, "Invalid local role", 403)
        return {"id": "local-" + role, "role": role, "local": True}
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    ops.require(
        claims.get("sub")
        and claims.get("token_use") == "access"
        and {"openid", "aws.cognito.signin.user.admin"}.intersection(claims.get("scope", "").split()),
        "Sign in required",
        401,
    )
    principal = repo.get("PRINCIPAL", claims["sub"])
    ops.require(
        principal and principal.get("active") and principal["role"] in ontology.ACTIONS,
        "No active workspace assignment",
        403,
    )
    return {
        "id": claims["sub"],
        "role": principal["role"],
        "stateCode": principal.get("stateCode"),
        "districtCode": principal.get("districtCode"),
        "local": False,
    }


def allowed(p, row):
    return all(not p.get(k) or p[k] == row.get(k) for k in ("stateCode", "districtCode"))


def budget(repo, p, kind, limit):
    key = "BUDGET#" + p["id"], now_iso()[:13] + "#" + kind
    prior = repo.get(*key)
    ops.require(not prior or prior["count"] < limit, "Hourly job limit reached", 429)
    op = (
        {"update": key, "expect": {"count": prior["count"]}, "add": {"count": 1}}
        if prior
        else {"put": {"pk": key[0], "sk": key[1], "count": 1}, "ifNotExists": True}
    )
    repo.transact([op])


def planner(repo, p, b):
    from continuum.copilot import supervise
    from handlers.copilot import choose

    return supervise(repo, p, b, choose, budget)


def handle(repo, p, method, path, b):
    if method == "GET":
        if path == "overview":
            data = compact.overview()
            if p.get("stateCode"):
                data["states"] = [s for s in data["states"] if s["stateCode"] == p["stateCode"]]
            if p.get("stateCode") or p.get("districtCode"):
                data["scenarios"] = visible_disruptions(p)
            return {
                **data,
                "person": p,
                "roles": list(ontology.ACTIONS) if p["local"] else [],
                "forecastEnabled": bool(os.getenv("FORECAST_QUEUE")),
            }
        if path == "districts":
            return [x for x in compact.districts(b["stateCode"]) if allowed(p, x)]
        if path == "facilities":
            rows = net.compact_facilities(b["districtCode"])
            ops.check_scope(p, rows[0])
            return rows
        if path == "products":
            ops.check_scope(p, net.facility(b["facilityId"]))
            return compact.products(b["facilityId"])
        if path == "history":
            ops.check_scope(p, net.facility(b["facilityId"]))
            days = ops.number(int(b.get("days", 90)), 1, 90)
            return compact.history(b["facilityId"], b["productId"], days)
        if path == "forecast":
            return ops.run_record(repo, p, b["id"])
        if path == "runs":
            site = compact.facility(b["facilityId"])
            ops.check_scope(p, site)
            ops.require(b["productId"] in net.COMPACT_PRODUCTS, "Unknown product")
            return repo.query(
                "RUNS#" + site["facilityId"] + "#" + b["productId"], newest_first=True, limit=20
            )
        if path == "corridor":
            ops.require(not p.get("districtCode") and not p.get("stateCode"), "National role required", 403)
            return net.corridor(recalled=bool(repo.get("RECALL", "odisha")))
        if path == "notices":
            f = net.facility(b["facilityId"])
            ops.check_scope(p, f)
            return compact.advisories(b["facilityId"])
        if path == "ontology":
            return {
                **ontology.registry(repo),
                "branches": repo.query("BRANCH")
                if p["role"] in ("reviewer", "steward") and not p.get("stateCode")
                else [],
            }
        if path == "activity":

            def rows(pk):
                return [x for x in repo.query(pk, newest_first=True, limit=250) if allowed(p, x)]

            return {
                "plans": sorted(rows("DECISION"), key=lambda x: x["createdAt"], reverse=True),
                "events": rows("EVENTS"),
                "orders": rows("ORDER"),
                "exceptions": rows("DISCREPANCY"),
            }
    if method == "POST":
        if path == "routes":
            ops.check_scope(p, compact.facility(b["facilityId"]))
            return compact.routes(b["facilityId"], b["productId"], b.get("closed", []))
        if path in ("draft", "action", "order", "recall"):
            ops.require(re.fullmatch(r"[\w-]{6,100}", b["requestId"]), "Request ID required")
        if path == "evaluate":
            a = ops.evaluate(repo, p, b)
            return {
                **a,
                "derived": ontology.execute(repo, p, a, compact.history(b["facilityId"], b["productId"])),
            }
        if path == "allocate":
            ops.require(
                1 <= len(b["facilities"]) <= 40 and len(set(b["facilities"])) == len(b["facilities"]),
                "Choose up to 40 distinct sites",
            )
            inputs = [{**b, "facilityId": f, "closed": [], "forecastId": None} for f in b["facilities"]]
            ranking = [ops.evaluate(repo, p, x) for x in inputs]
            ranking.sort(
                key=lambda a: (-a["before"]["unmet"], -a["before"]["reserveGap"], a["params"]["facilityId"])
            )
            used = {}
            return [ops.evaluate(repo, p, x["params"], used) for x in ranking]
        if path == "forecast":
            ops.permit(p, "planner", "analyst")
            budget(repo, p, "forecast", 12)
            return ops.request_forecast(repo, p, b)
        if path == "ask":
            budget(repo, p, "planner", 30)
            return planner(repo, p, b)
        if path == "draft":
            return ops.create(repo, p, b)
        if path == "action":
            return ops.transition(repo, p, b)
        if path == "define":
            return ontology.define(repo, p, b)
        if path == "publish":
            return ontology.publish(repo, p, b)
        if path == "recall":
            ops.permit(p, "quality")
            ops.require(
                not p.get("districtCode") and not p.get("stateCode"), "National quality role required", 403
            )
            ops.require(2 <= len(b["reason"].strip()) <= 400, "Recall reason required")
            r = net.corridor(recalled=True)
            if not repo.get("RECALL", "odisha"):
                repo.transact(
                    [
                        {
                            "put": {"pk": "RECALL", "sk": "odisha", "actor": p["id"], "at": now_iso()},
                            "ifNotExists": True,
                        },
                        ops.event(p, {}, "BATCH_RECALLED", r["batchId"], reason=b["reason"]),
                    ]
                )
            return r
        if path == "order":
            return ops.advance_order(repo, p, b)
    raise ApiError(404, "not_found", "Unknown operation")


def handler(event, context=None):
    def reply(status, obj):
        return {
            "statusCode": status,
            "headers": {"content-type": "application/json", "cache-control": "no-store"},
            "body": json.dumps(obj, allow_nan=False),
        }

    try:
        repo = get_repo()
        p = identity(repo, event)
        method = event["requestContext"]["http"]["method"]
        raw = event.get("body") or "{}"
        ops.require(len(raw) <= 32768, "Request too large", 413)
        if event.get("isBase64Encoded"):
            raw = base64.b64decode(raw)
        body = json.loads(raw) if method == "POST" else (event.get("queryStringParameters") or {})
        ops.require(isinstance(body, dict), "Object required")
        return reply(200, handle(repo, p, method, event["rawPath"].removeprefix("/v2/"), body))
    except ApiError as e:
        return reply(e.status, {"error": e.code, "message": e.message})
    except ConflictError:
        return reply(409, {"error": "conflict", "message": "The record changed. Refresh and review."})
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return reply(422, {"error": "bad_request", "message": "Check the selected objects and parameters."})
    except Exception:
        logging.exception("Workspace request failed")
        return reply(500, {"error": "internal", "message": "Request failed. Check the service logs."})
