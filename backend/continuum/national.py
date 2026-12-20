"""National simulation. Physical stock, commitments and forecast runs have separate identities."""

from __future__ import annotations

import datetime as dt
import math
import os
import json
from collections import defaultdict
from uuid import uuid4

from . import compact as net
from .reference import canonical_hash
from .service import ApiError
from .repo import ConflictError
from .workflow import now_iso


def require(ok, message, status=422):
    if not ok:
        raise ApiError(
            status, "forbidden" if status == 403 else "invalid" if status == 422 else "conflict", message
        )


def number(value, low, high):
    require(type(value) is int and low <= value <= high, f"Expected an integer between {low} and {high}")
    return value


def check_scope(person, obj):
    for field in ("stateCode", "districtCode"):
        if person.get(field):
            require(person[field] == obj.get(field), "Outside your assigned area", 403)


def permit(person, *roles):
    require(person["role"] in roles, "Your role cannot perform this action", 403)


def ledger_key(fid, sku):
    return "STOCK#" + fid, sku


def balance(repo, fid, sku):
    return repo.get(*ledger_key(fid, sku)) or {
        "v": 0,
        "credit": 0,
        "reserved": 0,
        "held": 0,
        "outbound": 0,
        "incoming": {},
    }


def amend(fid, sku, prior, **updates):
    row = {**prior, **updates, "v": prior["v"] + 1}
    if not prior["v"]:
        return {"put": {"pk": "STOCK#" + fid, "sk": sku, **row}, "ifNotExists": True}
    return {"update": ledger_key(fid, sku), "expect": {"v": prior["v"]}, "set": {**updates, "v": row["v"]}}


def stock(repo, person, fid, sku):
    p = net.position(fid, sku)
    check_scope(person, p)
    movements = balance(repo, fid, sku)
    p["available"] += movements["credit"] - movements["reserved"] - movements["outbound"]
    p["held"] += movements["held"]
    p["onHand"] += movements["credit"] + movements["held"] - movements["outbound"]
    p["reserved"] += movements["reserved"]
    p["version"] = movements["v"]
    p["incoming"] = movements["incoming"]
    p["onOrder"] = movements.get("onOrder", 0)
    for src in p["sources"]:
        m = balance(repo, src["facilityId"], sku)
        src["version"] = m["v"]
        # Receipts are separate batches, never merge their quantities into the original donor lot.
        src["available"] -= m["outbound"] + m["reserved"]
    return p


def run_record(repo, person, run_id):
    row = repo.get("FORECAST", run_id)
    require(row is not None, "Forecast run missing", 404)
    check_scope(person, row)
    if row["status"] == "queued":
        import boto3

        s3 = boto3.client("s3")
        try:
            data = s3.get_object(Bucket=os.environ["RUN_BUCKET"], Key=f"forecast/{run_id}.json")
        except s3.exceptions.NoSuchKey:
            return row
        result = json.loads(data["Body"].read())
        require(result["id"] == run_id, "Unexpected forecast result", 409)
        status = "failed" if result.get("error") else "ready"
        try:
            repo.transact(
                [
                    {
                        "update": ("FORECAST", run_id),
                        "expect": {"status": "queued"},
                        "set": {"status": status, "result": result},
                    },
                    event(
                        person,
                        row,
                        "FORECAST_RETRIEVED",
                        run_id,
                        status=status,
                        translator=result.get("translator"),
                        steering=result.get("steering"),
                    ),
                ]
            )
        except ConflictError:
            return repo.get("FORECAST", run_id)
        row.update(status=status, result=result)
    return row


def request_forecast(repo, person, body):
    row, writes = prepare_forecast(person, body)
    repo.transact(writes)
    return row


def prepare_forecast(person, body):
    """Commit the forecast outbox, index and audit in the caller's transaction."""
    fid, sku = body["facilityId"], body["productId"]
    p = net.position(fid, sku)
    check_scope(person, p)
    note = body.get("note", "").strip()
    source_id = body.get("bulletinId")
    if source_id:
        notice = next((n for n in net.advisories(fid) if n["bulletinId"] == source_id), None)
        require(
            notice and notice["eligibleForSteering"] and note == notice["text"],
            "Choose a current demand notice for this facility",
        )
    require(len(note) <= 1000, "Context is too long")
    series = net.history(fid, sku, days=90)
    horizon = number(body.get("horizon", 28), 7, 56)
    run = uuid4().hex
    row = {
        "pk": "FORECAST",
        "sk": run,
        "id": run,
        "actor": person["id"],
        "createdAt": now_iso(),
        "facilityId": fid,
        "productId": sku,
        "stateCode": p["stateCode"],
        "districtCode": p["districtCode"],
        "cutoff": series[-1]["date"],
        "historyHash": canonical_hash(series),
        "horizon": horizon,
        "context": note,
        "bulletinId": source_id,
        "origin": "published notice" if source_id else "officer hypothesis" if note else "series only",
        "datasetId": net.overview()["datasetId"],
        "status": "queued",
    }
    if not os.getenv("FORECAST_QUEUE"):
        row["status"] = "control"
        row["result"] = {
            "model": "7-day control",
            "steering": "unavailable",
            "baseline": [{"p50": p["dailyUse"]} for _ in range(horizon)],
        }
    index = {
        "pk": "RUNS#" + fid + "#" + sku,
        "sk": row["createdAt"] + "#" + run,
        "id": run,
        "createdAt": row["createdAt"],
        "horizon": horizon,
        "origin": row["origin"],
    }
    return row, [
        {"put": row, "ifNotExists": True},
        {"put": index, "ifNotExists": True},
        event(person, row, "FORECAST_REQUESTED", run),
    ]


def trajectory(p, rates, extra=()):
    """Integrate demand between individual supply arrivals. A later receipt cannot erase an earlier gap."""
    receipts = defaultdict(int)
    for line in [*p["incoming"].values(), *extra]:
        receipts[float(line["arrival"])] += line["units"]
    day, physical, unmet, worst, first = 0.0, float(p["available"]), 0.0, 0.0, None
    points = [{"day": 0, "units": physical}]
    for t in sorted(set(range(1, len(rates) + 1)) | {x for x in receipts if 0 <= x < len(rates)}):
        rate = rates[min(len(rates) - 1, int(day))]
        end = physical - rate * (t - day)
        if end < p["reserve"] and first is None:
            first = day + max(physical - p["reserve"], 0) / rate if rate else day
        unmet += max(-end, 0)
        physical = max(end, 0)
        worst = max(worst, p["reserve"] + unmet - physical)
        points.append({"day": t, "units": round(physical, 1)})
        if receipts[t]:
            physical += receipts[t]
            points.append({"day": t, "units": round(physical, 1)})
        day = t
    return {
        "points": points,
        "reserveGap": max(0, math.ceil(worst - 1e-7)),
        "unmet": math.ceil(unmet - 1e-7),
        "breach": None if first is None else round(first, 2),
    }


def evaluate(repo, person, body, used=None):
    fid, sku = body["facilityId"], body["productId"]
    p = stock(repo, person, fid, sku)
    delay = number(body.get("delay", 0), 0, 21)
    days = max(1, math.ceil(p["etaDays"] + delay))
    override = number(body.get("dailyUse", 0), 0, 10000000)
    rates = [override or p["dailyUse"]] * days
    model = "Manual scenario" if override else "Issue history control"
    run = body.get("forecastId")
    branch = body.get("branch", "baseline")
    require(branch in ("baseline", "steered"), "Unknown forecast branch")
    require(run or branch == "baseline", "Select a forecast first")
    evidence = None
    if run:
        record = run_record(repo, person, run)
        require(
            record["facilityId"] == fid
            and record["productId"] == sku
            and not override
            and record["datasetId"] == net.overview()["datasetId"],
            "Forecast scope mismatch",
            409,
        )
        result = record.get("result", {})
        require(
            record["status"] in ("ready", "control") and len(result.get(branch) or []) >= days,
            "Select an available forecast covering the entire window.",
            409,
        )
        if branch == "steered":
            require(
                result.get("steering") == "applied" and body.get("reviewed") is True,
                "Review the original note, translated statements and dates first",
                409,
            )
        rates = [float(x["p50"]) for x in result[branch][:days]]
        model = result["model"]
        evidence = {
            "run": run,
            "historyHash": record["historyHash"],
            "cutoff": record["cutoff"],
            "branch": branch,
            "revision": result.get("revision"),
            "origin": record["origin"],
            "context": record["context"] if branch == "steered" else None,
            "translator": result.get("translator") if branch == "steered" else None,
            "translation": result.get("translation") if branch == "steered" else None,
        }
    closed = body.get("closed", [])
    require(
        isinstance(closed, list) and all(c in {s["segmentId"] for s in p["sources"]} for c in closed),
        "Unknown lane",
    )
    before = trajectory(p, rates)
    used = {} if used is None else used
    outstanding = sum(x["units"] for x in p["incoming"].values() if x["arrival"] < days)
    remaining = min(
        before["reserveGap"],
        max(0, math.ceil(sum(rates) + p["reserve"] - p["available"] - outstanding - p["onOrder"])),
    )
    proposed, candidates = [], []
    for s in sorted(p["sources"], key=lambda x: (x["minutes"], x["expiry"], x["facilityId"])):
        k = s["facilityId"], sku, s["lotId"]
        arrival = max(0.001, round(s["minutes"] / 1440, 4))
        expires = dt.date.fromisoformat(s["expiry"][:10]) <= dt.date.fromisoformat(
            p["asOf"][:10]
        ) + dt.timedelta(days=days)
        protected = s["reserve"] + math.ceil(s["dailyUse"] * max(days, s["etaDays"]))
        free = max(0, min(s["capacity"], s["available"] - protected - used.get(k, 0)))
        reason = (
            "Closed"
            if s["segmentId"] in closed
            else "Expires"
            if expires
            else "Late"
            if arrival >= days
            else "Protected"
            if not free
            else "Eligible"
        )
        units = min(free, remaining) if reason == "Eligible" else 0
        candidates.append({**s, "protected": protected, "free": free, "reason": reason, "proposed": units})
        if units:
            proposed.append(
                {
                    "from": s["facilityId"],
                    "name": s["name"],
                    "lot": s["lotId"],
                    "expiry": s["expiry"],
                    "segmentId": s["segmentId"],
                    "arrival": arrival,
                    "units": units,
                    "version": s["version"],
                }
            )
            remaining -= units
            used[k] = used.get(k, 0) + units
    p.pop("sources")
    params = {
        "facilityId": fid,
        "productId": sku,
        "delay": delay,
        "closed": sorted(set(closed)),
        "forecastId": run,
        "branch": branch,
        "dailyUse": override,
        "reviewed": branch == "steered",
    }
    after = trajectory(p, rates, proposed)
    payload = {
        "position": p,
        "params": params,
        "proposed": proposed,
        "before": before,
        "after": after,
        "days": days,
        "model": model,
        "evidence": evidence,
        "demand": rates,
        "candidates": candidates,
        "requisition": max(
            0,
            math.ceil(
                sum(rates)
                + p["reserve"]
                - p["available"]
                - p["onOrder"]
                - sum(x["units"] for x in proposed)
                - sum(x["units"] for x in p["incoming"].values() if x["arrival"] < days)
            ),
        ),
    }
    payload["previewId"] = canonical_hash(payload)
    return payload


def event(person, obj, action, object_id, **detail):
    stamp = dt.datetime.now(dt.timezone.utc).isoformat()
    return {
        "put": {
            "pk": "EVENTS",
            "sk": stamp + "#" + uuid4().hex,
            "at": stamp,
            "actor": person["id"],
            "role": person["role"],
            "stateCode": obj.get("stateCode"),
            "districtCode": obj.get("districtCode"),
            "action": action,
            "objectId": object_id,
            "detail": detail,
        },
        "ifNotExists": True,
    }


def create(repo, person, body):
    permit(person, "planner")
    key = canonical_hash([person["id"], body["requestId"]])
    intent = canonical_hash(body)
    prior = repo.get("DECISION", key)
    if prior:
        check_scope(person, prior)
        require(prior.get("intent") == intent, "Request bound to another draft", 409)
        return prior
    preview = evaluate(repo, person, body)
    require(preview["previewId"] == body["previewId"], "Stock changed. Review a fresh forecast.", 409)
    require(preview["proposed"] or preview["requisition"], "This plan requires no movement.")
    p = preview["position"]
    plan = {
        "pk": "DECISION",
        "sk": key,
        "id": key,
        "intent": intent,
        "owner": person["id"],
        "createdAt": now_iso(),
        "version": 1,
        "stateCode": p["stateCode"],
        "districtCode": p["districtCode"],
        "status": "DRAFT",
        "preview": preview,
    }
    # Traverse Position → Decision without scanning other sites' plans. Resolve the
    # live decision by ID when reading this link so later transitions stay current.
    link = {
        "pk": "DECISIONS#" + p["facilityId"] + "#" + p["productId"],
        "sk": plan["createdAt"] + "#" + key,
        "id": key,
    }
    repo.transact(
        [
            {"put": plan, "ifNotExists": True},
            {"put": link, "ifNotExists": True},
            event(person, plan, "DRAFT", key, preview=preview["previewId"]),
        ]
    )
    return plan


def transition(repo, person, body):
    key, cmd = body["id"], body["action"]
    plan = repo.get("DECISION", key)
    require(plan, "Unknown decision", 404)
    check_scope(person, plan)
    prior = repo.get("REQUEST#" + person["id"], body["requestId"])
    digest = canonical_hash(body)
    if prior:
        require(prior["intent"] == digest, "Request bound to another intent", 409)
        return plan
    roles = {
        "submit": "planner",
        "approve": "reviewer",
        "reject": "reviewer",
        "cancel": "planner",
        "dispatch": "dispatcher",
        "receive": "receiver",
        "release": "quality",
        "dispose": "quality",
    }
    require(cmd in roles, "Invalid action")
    permit(person, roles[cmd])
    require(plan["version"] == body["version"], "Refresh the changed decision", 409)
    reason = body.get("reason", "").strip()
    require(2 <= len(reason) <= 400, "Supply a decision reason")
    source, target = {
        "submit": ("DRAFT", "IN_REVIEW"),
        "reject": ("IN_REVIEW", "REJECTED"),
        "approve": ("IN_REVIEW", "RESERVED"),
        "cancel": ("RESERVED", "CANCELLED"),
        "dispatch": ("RESERVED", "IN_TRANSIT"),
        "receive": ("IN_TRANSIT", "RECEIVED"),
        "release": ("HELD", "RELEASED"),
        "dispose": ("HELD", "DISPOSED"),
    }[cmd]
    if cmd == "cancel" and plan["status"] == "REQUISITIONED":
        source = "REQUISITIONED"
    require(plan["status"] == source, "Invalid transition", 409)
    if cmd in ("submit", "cancel"):
        require(person["id"] == plan["owner"], "Only the planner who owns the draft can do this", 403)
    if cmd in ("approve", "reject"):
        require(person["id"] != plan["owner"], "An independent reviewer is required", 403)
    preview = plan["preview"]
    p, lines = preview["position"], preview["proposed"]
    fid, sku = p["facilityId"], p["productId"]
    dest = balance(repo, fid, sku)
    pending = dest["incoming"]
    updates, ops = {}, []
    if cmd in ("submit", "approve"):
        current = evaluate(repo, person, preview["params"])
        require(current["previewId"] == preview["previewId"], "Stale draft. Create a new revision.", 409)
    if cmd in ("approve", "dispatch", "cancel"):
        if not lines and cmd != "cancel":
            require(cmd == "approve", "No transfers")
            target = "REQUISITIONED"
        for n, x in enumerate(lines):
            old = balance(repo, x["from"], sku)
            u = x["units"]
            if cmd == "approve":
                require(old["v"] == x["version"], "Stock changed", 409)
                pending[f"{key}-{n}"] = x
            else:
                require(old["reserved"] >= u, "Reservation unavailable", 409)
            if cmd == "cancel":
                del pending[f"{key}-{n}"]
            ops.append(
                amend(
                    x["from"],
                    sku,
                    old,
                    reserved=old["reserved"] + (u if cmd == "approve" else -u),
                    outbound=old["outbound"] + (u if cmd == "dispatch" else 0),
                )
            )
        if cmd == "approve" and preview["requisition"]:
            ops.append(
                {
                    "put": {
                        "pk": "ORDER",
                        "sk": key,
                        "units": preview["requisition"],
                        "status": "REQUESTED",
                        "productId": sku,
                        "facilityId": fid,
                        "stateCode": plan["stateCode"],
                        "districtCode": plan["districtCode"],
                        "simulated": True,
                    },
                    "ifNotExists": True,
                }
            )
        if cmd == "cancel" and preview["requisition"]:
            ops.append(
                {"update": ("ORDER", key), "expect": {"status": "REQUESTED"}, "set": {"status": "CANCELLED"}}
            )
        if lines or preview["requisition"]:
            ordered = (
                dest.get("onOrder", 0)
                + preview["requisition"] * {"approve": 1, "cancel": -1, "dispatch": 0}[cmd]
            )
            require(ordered >= 0, "Order balance changed", 409)
            ops.append(amend(fid, sku, dest, incoming=pending, onOrder=ordered))
    if cmd == "receive":
        units = sum(x["units"] for x in lines)
        received = number(body["received"], 0, units)
        held = number(body["held"], 0, received)
        require(body.get("condition") in ("good", "damaged", "unknown"), "Unknown condition")
        if body["condition"] != "good":
            held = received
        for n in range(len(lines)):
            del pending[f"{key}-{n}"]
        updates.update(received=received, held=held, missing=units - received, condition=body["condition"])
        if held:
            target = "HELD"
        if units != received:
            ops.append(
                {
                    "put": {
                        "pk": "DISCREPANCY",
                        "sk": key,
                        "missing": units - received,
                        "status": "OPEN",
                        "stateCode": plan["stateCode"],
                        "districtCode": plan["districtCode"],
                    }
                }
            )
        ops.append(
            amend(
                fid,
                sku,
                dest,
                incoming=pending,
                credit=dest["credit"] + received - held,
                held=dest["held"] + held,
            )
        )
    if cmd in ("release", "dispose"):
        qty = plan["held"]
        require(dest["held"] >= qty, "Held quantity no longer available", 409)
        ops.append(
            amend(
                fid,
                sku,
                dest,
                held=dest["held"] - qty,
                credit=dest["credit"] + (qty if cmd == "release" else 0),
            )
        )
    updates.update(status=target, version=plan["version"] + 1, modifiedAt=now_iso(), lastActor=person["id"])
    ops.extend(
        [
            {
                "update": ("DECISION", key),
                "expect": {"version": plan["version"], "status": source},
                "set": updates,
            },
            {
                "put": {"pk": "REQUEST#" + person["id"], "sk": body["requestId"], "intent": digest},
                "ifNotExists": True,
            },
            event(person, plan, cmd.upper(), key, reason=reason, **updates),
        ]
    )
    repo.transact(ops)
    return {**plan, **updates}


def advance_order(repo, person, body):
    """Procurement uses the same optimistic ledger as transfers. No credit before receipt."""
    key, cmd = body["id"], body["action"]
    order = repo.get("ORDER", key)
    require(order, "Order missing", 404)
    check_scope(person, order)
    transitions = {
        "acknowledge": ("REQUESTED", "ACKNOWLEDGED", "procurement"),
        "ship": ("ACKNOWLEDGED", "SHIPPED", "procurement"),
        "accept": ("SHIPPED", "RECEIVED", "receiver"),
    }
    require(cmd in transitions, "Invalid order action")
    source, target, role = transitions[cmd]
    permit(person, role)
    request_key = "REQUEST#" + person["id"]
    prior = repo.get(request_key, body["requestId"])
    digest = canonical_hash(body)
    if prior:
        require(prior["intent"] == digest, "Request bound to another intent", 409)
        return {"status": order["status"]}
    require(order["status"] == source, "Order changed", 409)
    ops = [
        {"update": ("ORDER", key), "expect": {"status": source}, "set": {"status": target}},
        {"put": {"pk": request_key, "sk": body["requestId"], "intent": digest}, "ifNotExists": True},
        event(person, order, "ORDER_" + target, key, units=order["units"]),
    ]
    if cmd == "accept":
        require(body.get("verified") is True, "Confirm the full quantity has passed inspection")
        fid, sku, units = order["facilityId"], order["productId"], order["units"]
        dest = balance(repo, fid, sku)
        require(dest.get("onOrder", 0) >= units, "Order balance changed", 409)
        ops.append(amend(fid, sku, dest, onOrder=dest["onOrder"] - units, credit=dest["credit"] + units))
    repo.transact(ops)
    return {"status": target}
