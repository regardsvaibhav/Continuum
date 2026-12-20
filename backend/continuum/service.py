"""Typed object queries shared by the officer interface and the planning agent."""
from __future__ import annotations

import copy as _copy
import datetime as dt
import math

from . import engine
from .ingest import ingest
from .reference import canonical_hash, get_reference

PRESETS = {
    "baseline": {"name": "Usual conditions", "segmentDelays": {}, "closedSegments": [], "demandOverrides": {}},
    "snow-07": {"name": "Snowstorm: Banihal delay, Hospital A demand up",
                "segmentDelays": {"NH44-BANIHAL": 4}, "closedSegments": ["RAZDAN-PASS", "SADHNA-PASS"],
                "demandOverrides": {"ANT-A|AMX500": 800}},
    "snow-07-C-closed": {"name": "Snowstorm + Lidder road to Hospital C closed",
                         "segmentDelays": {"NH44-BANIHAL": 4},
                         "closedSegments": ["RAZDAN-PASS", "SADHNA-PASS", "LIDDER"],
                         "demandOverrides": {"ANT-A|AMX500": 800}},
}


class ApiError(Exception):
    def __init__(self, status, code, message, extra=None):
        super().__init__(message)
        self.status, self.code, self.message, self.extra = status, code, message, extra or {}


# ------------------------------------------------------------------ scenario
def normalize_scenario(params: dict | str | None) -> dict:
    if params is None or params == "":
        params = "baseline"
    if isinstance(params, str):
        if params not in PRESETS:
            raise ApiError(400, "unknown_scenario", f"Unknown scenario preset {params}")
        params = PRESETS[params]
    ref = get_reference()
    if not isinstance(params, dict):
        raise ApiError(400, "invalid_scenario", "Expected scenario parameters.")
    raw = params.get("segmentDelays", {})
    usage = params.get("demandOverrides", {})
    roads = params.get("closedSegments", [])
    if (not isinstance(raw, dict) or not isinstance(usage, dict) or not isinstance(roads, list)
            or any(type(v) is not int or not 0 <= v <= 90 for v in raw.values())
            or any(not isinstance(x, str) for x in roads)
            or any(k not in ref.recent or type(v) not in (float, int) or not 0 <= v <= 10000000
                   for k,v in usage.items())):
        raise ApiError(400, "invalid_scenario", "Check the affected IDs, delays and daily quantities.")
    delays = {k: v for k, v in raw.items() if v > 0}
    closed = sorted(set(params.get("closedSegments") or []))
    for s in list(delays) + closed:
        if s not in ref.seg:
            raise ApiError(400, "unknown_segment", f"Unknown road segment {s}")
    overrides = {k: float(v) for k, v in (params.get("demandOverrides") or {}).items() if v not in (None, "")}
    core = {"segmentDelays": delays, "closedSegments": closed, "demandOverrides": overrides}
    sid = None
    for pid, p in PRESETS.items():
        pc = {"segmentDelays": p["segmentDelays"], "closedSegments": sorted(p["closedSegments"]),
              "demandOverrides": {k: float(v) for k, v in p["demandOverrides"].items()}}
        if pc == core:
            sid = pid
    return {"scenarioId": sid or "scn-" + canonical_hash(core)[:8],
            "name": params.get("name") or (PRESETS[sid]["name"] if sid else "Custom scenario"), **core}


# ------------------------------------------------------------------ objects
def positions(repo, fac: str, prod: str) -> list[dict]:
    return repo.query(f"FAC#{fac}", f"POS#{prod}#")


def snapshot_id(repo) -> str | None:
    snap = repo.get("META", "SNAPSHOT")
    return f"s{snap['counter']}" if snap else None


def usable_units(lots: list[dict], on_date: dt.date) -> int:
    return sum(max(0, int(l["available"])) for l in lots if dt.date.fromisoformat(l["expiry"]) > on_date)


def get_position(repo, fac: str, prod: str) -> dict:
    ref = get_reference()
    if fac not in ref.fac or prod not in ref.prod:
        raise ApiError(404, "not_found", "Unknown facility or product")
    lots = positions(repo, fac, prod)
    return {
        "facilityId": fac, "productId": prod, "snapshotId": snapshot_id(repo),
        "usable": usable_units(lots, ref.snapshot_date), "reserve": ref.reserve(fac, prod),
        "lots": [{k: l.get(k) for k in ("lotId", "expiry", "onHand", "reserved", "held", "available",
                                        "holdReason", "version", "sourceEvents")} for l in lots],
    }


def forecast(fac: str, prod: str, scen: dict) -> dict:
    ref = get_reference()
    key = f"{fac}|{prod}"
    f = engine.forecast_daily(ref.series(fac, prod), ref.stockouts.get(key),
                              scen["demandOverrides"].get(key), ref.meta["forecastModel"])
    f["inputId"] = f"issues-{fac}-{prod}-{ref.recent_end}"
    f["recentDaily"] = ref.series(fac, prod)[-35:]
    return f


def delivery(fac: str, prod: str, scen: dict) -> dict | None:
    ref = get_reference()
    hit = ref.stop_of.get(fac)
    if not hit:
        return None
    sh, st = hit
    units = next((l["units"] for l in st["lines"] if l["productId"] == prod), 0)
    delay = sum(scen["segmentDelays"].get(s, 0) for s in st["segments"])
    blocked = [s for s in st["segments"] if s in scen["closedSegments"]]
    return {"shipmentId": sh["shipmentId"], "from": sh["from"], "baseEtaDays": st["etaDays"],
            "etaDays": None if blocked else st["etaDays"] + delay, "delayDays": delay, "blockedBy": blocked,
            "units": units, "segments": st["segments"]}


def _project(fac, prod, scen, lots=None, repo=None, receipts=(), with_series=True):
    ref = get_reference()
    if lots is None:
        lots = positions(repo, fac, prod)
    fc = forecast(fac, prod, scen)
    dl = delivery(fac, prod, scen)
    usable = usable_units(lots, ref.snapshot_date)
    if repo:
        incoming = repo.query(f"INBOUND#{fac}#{prod}")
        receipts = list(receipts) + [(x["arrivalDays"], x["units"], x["transferId"])
                                     for x in incoming if x["state"] in ("RESERVED", "DISPATCHED")]
    proj = engine.project_stock(usable, fc["dailyUse"], ref.reserve(fac, prod),
                                dl["etaDays"] if dl else None, dl["units"] if dl else 0,
                                receipts=receipts, with_series=with_series)
    return proj, fc, dl, lots


# ------------------------------------------------------------------ transfers
def find_sources(repo, scen: dict, dest: str, prod: str, horizon_days: float, deadline_days: float,
                 dest_delivery: dict | None) -> tuple[list[dict], list[dict], int]:
    ref = get_reference()
    min_expiry = ref.snapshot_date + dt.timedelta(days=math.ceil(horizon_days))
    feasible, excluded = [], []
    for link in ref.authorised_sources(dest):
        src = link["from"]
        sf = ref.fac[src]
        row = {"from": src, "fromName": sf["name"], "type": sf["type"], "segments": link["segments"]}
        closed = [s for s in link["segments"] if s in scen["closedSegments"]]
        if link["mode"] == "scheduled":
            arrival = dest_delivery["etaDays"] if dest_delivery and dest_delivery["etaDays"] is not None else None
            row["travelMinutes"] = None
            row["note"] = "Scheduled delivery only; keep it."
        else:
            delay = sum(scen["segmentDelays"].get(s, 0) for s in link["segments"])
            arrival = link["minutes"] / 1440.0 + delay
            row["travelMinutes"] = link["minutes"]
        row["arrivalDays"] = None if arrival is None else round(arrival, 4)
        lots = positions(repo, src, prod)
        eligible, lot_notes = [], []
        for l in lots:
            if l["held"] > 0 and l["available"] <= 0:
                lot_notes.append({"lotId": l["lotId"], "reason": "lot_on_hold", "detail": l.get("holdReason")})
                continue
            if dt.date.fromisoformat(l["expiry"]) <= min_expiry:
                lot_notes.append({"lotId": l["lotId"], "reason": "expires_before_use", "detail": l["expiry"]})
                continue
            if l["available"] > 0:
                eligible.append({"lotId": l["lotId"], "expiry": l["expiry"], "units": l["available"],
                                 "version": l["version"]})
        fc = forecast(src, prod, scen)
        protect_use = round(fc["dailyUse"] * horizon_days)
        protect_res = ref.reserve(src, prod)
        elig_units = sum(l["units"] for l in eligible)
        surplus = max(0, elig_units - protect_use - protect_res)
        row.update({"onHand": sum(l["onHand"] for l in lots), "eligibleUnits": elig_units,
                    "protectedUse": protect_use, "protectedReserve": protect_res, "surplus": surplus,
                    "lotNotes": lot_notes, "lots": eligible,
                    "cost": round((link.get("km") or 0) * link.get("costPerUnitKm", 0), 4)})
        if link["mode"] == "scheduled":
            row["reason"] = "scheduled_delivery"
            excluded.append(row)
        elif closed:
            row["reason"] = "route_closed"
            row["detail"] = ", ".join(closed)
            excluded.append(row)
        elif surplus <= 0:
            row["reason"] = "lot_on_hold" if lot_notes and not eligible else "no_surplus"
            excluded.append(row)
        elif arrival is None or arrival > deadline_days:
            row["reason"] = "arrives_after_deadline"
            excluded.append(row)
        else:
            feasible.append(row)
    feasible.sort(key=lambda r: (r["arrivalDays"], r["cost"], min(l["expiry"] for l in r["lots"])))
    not_authorised = len([f for f in ref.facilities if f["facilityId"] != dest]) - len(ref.authorised_sources(dest))
    return feasible, excluded, not_authorised


def plan_transfers(repo, scen: dict, dest: str, prod: str) -> dict:
    ref = get_reference()
    if dest not in ref.fac or ref.fac[dest]["type"] != "hospital":
        raise ApiError(404, "not_found", "Destination must be a hospital")
    if prod not in ref.prod:
        raise ApiError(404, "not_found", "Unknown product")
    before, fc, dl, dest_lots = _project(dest, prod, scen, repo=repo)
    horizon = before["planningDays"]
    deadline = before["firstBelowReserveDays"]
    if not deadline:  # never breached, or already below reserve now
        deadline = before["firstShortfallDays"] or horizon
    feasible, excluded, not_auth = find_sources(repo, scen, dest, prod, horizon, deadline, dl)
    lines, short = engine.allocate(_copy.deepcopy(feasible), before["reserveGap"])
    receipts = [(l["arrivalDays"], l["units"], f"transfer {l['from']}") for l in lines]
    after, *_ = _project(dest, prod, scen, lots=dest_lots, repo=repo, receipts=receipts)
    requisition = None
    if after["reserveGap"] > 0 or after["demandGap"] > 0:
        supplier_eta = dl["etaDays"] if dl else None
        requisition = {
            "units": int(math.ceil(after["reserveGap"])), "demandUnits": int(math.ceil(after["demandGap"])),
            "supplier": "WH-JMU", "supplierName": ref.fac["WH-JMU"]["name"],
            "earliestArrivalDays": supplier_eta,
            "afterReserveDeadline": supplier_eta is None or supplier_eta > deadline,
            "state": "DRAFT", "note": "Simulated only. No external order is sent.",
        }
    evidence = sorted({f"stock-{dest}-{l['lotId']}-v{l['version']}" for l in dest_lots}
                      | {f"stock-{l['from']}-{l['lot']}-v{l['lotVersion']}" for l in lines}
                      | {f"road-{s}-{'closed' if s in scen['closedSegments'] else 'open'}"
                         for r in feasible + excluded for s in r["segments"] if s in ref.seg}
                      | {f"forecast-{dest}-{prod}-{fc['modelVersion']}", fc["inputId"]}
                      | ({f"delivery-{dl['shipmentId']}"} if dl else set()))
    assumptions = [
        "Uniform daily consumption; deliveries arrive after the stated number of full days.",
        f"Daily use {round(fc['dailyUse'])} units ({fc['method']}).",
        "Sources keep their own forecast use for the same horizon plus their reserve.",
        "Batches must not expire within the planning horizon; held batches are excluded.",
    ]
    core = {"scenario": {k: scen[k] for k in ("segmentDelays", "closedSegments", "demandOverrides")},
            "facility": dest, "product": prod,
            "proposed": [{k: l[k] for k in ("from", "lot", "units", "lotVersion")} for l in lines],
            "requisition": requisition and {k: requisition[k] for k in ("units", "demandUnits")},
            "evidence": evidence}
    return {
        "scenarioId": scen["scenarioId"], "scenarioName": scen["name"], "snapshotId": snapshot_id(repo),
        "facility": dest, "facilityName": ref.fac[dest]["name"], "product": prod,
        "productLabel": ref.prod[prod]["label"], "unit": "each",
        "proposed": lines, "candidates": feasible, "excluded": excluded, "notAuthorisedCount": not_auth,
        "needUnits": before["reserveGap"], "demandGapUnits": before["demandGap"],
        "projectedEndUnits": after["projectedEndUnits"], "unmetDemandUnits": after["demandGap"],
        "reserveGapUnits": after["reserveGap"], "reserveDeadlineDays": deadline,
        "requisition": requisition, "before": before, "after": after, "forecast": fc, "delivery": dl,
        "assumptions": assumptions, "evidence": evidence, "planHash": canonical_hash(core), "state": "PROPOSAL",
    }


# ------------------------------------------------------------------ views
def evaluate(repo, params, fac: str, prod: str) -> dict:
    ref = get_reference()
    scen = normalize_scenario(params)
    base = normalize_scenario("baseline")
    plan = plan_transfers(repo, scen, fac, prod)
    baseline, *_ = _project(fac, prod, base, repo=repo)
    f = ref.fac[fac]
    surv = ref.surveillance_for(f["district"])
    return {"scenario": scen, "facility": f, "product": ref.prod[prod], "position": get_position(repo, fac, prod),
            "baseline": baseline, "plan": plan, "surveillance": surv}


def overview(repo, params, prod: str) -> dict:
    ref = get_reference()
    scen = normalize_scenario(params)
    by_fac = {}
    for p in repo.by_product(prod):
        by_fac.setdefault(p["facilityId"], []).append(p)
    rows = []
    counts = {"ok": 0, "warning": 0, "critical": 0}
    for f in ref.facilities:
        lots = by_fac.get(f["facilityId"], [])
        row = {"facilityId": f["facilityId"], "name": f["name"], "type": f["type"], "district": f["district"],
               "lat": f["lat"], "lon": f["lon"], "usable": usable_units(lots, ref.snapshot_date)}
        if f["type"] == "hospital":
            proj, fc, dl, _ = _project(f["facilityId"], prod, scen, lots=lots, repo=repo, with_series=False)
            st = engine.status_of(proj)
            counts[st] += 1
            row.update({"status": st, "coverDays": proj["coverDays"], "deliveryDays": proj["deliveryDays"],
                        "demandGap": proj["demandGap"], "reserveGap": proj["reserveGap"],
                        "firstShortfallDays": proj["firstShortfallDays"], "dailyUse": round(fc["dailyUse"], 1),
                        "delayDays": dl["delayDays"] if dl else 0, "blockedBy": dl["blockedBy"] if dl else []})
        else:
            row["status"] = "store"
        rows.append(row)
    return {"scenario": scen, "product": ref.prod[prod], "facilities": rows, "counts": counts}


def trace_impact(repo, params, segment: str) -> dict:
    ref = get_reference()
    scen = normalize_scenario(params)
    if segment not in ref.seg:
        raise ApiError(404, "not_found", f"Unknown segment {segment}")
    shipments, warnings = [], []
    for sh in ref.shipments:
        stops = [st for st in sh["stops"] if segment in st["segments"]]
        if not stops:
            continue
        affected = []
        for st in stops:
            at_risk = []
            for pos_prod in sorted({ln["productId"] for ln in st["lines"]}):
                proj, *_ = _project(st["facilityId"], pos_prod, scen, repo=repo, with_series=False)
                if proj["reserveGap"] > 0:
                    at_risk.append({"productId": pos_prod, "status": engine.status_of(proj),
                                    "demandGap": proj["demandGap"], "reserveGap": proj["reserveGap"]})
            affected.append({"facilityId": st["facilityId"], "name": ref.fac[st["facilityId"]]["name"],
                             "atRiskProducts": at_risk})
        shipments.append({"shipmentId": sh["shipmentId"], "district": sh["district"], "recipients": affected})
    transfer_links = [{"from": l["from"], "to": l["to"]} for l in ref.links if segment in l["segments"]]
    if not shipments and not transfer_links:
        warnings.append("No shipments or transfer links reference this segment.")
    return {"segment": ref.seg[segment], "scenarioId": scen["scenarioId"], "shipments": shipments,
            "transferLinks": transfer_links, "warnings": warnings}


def lineage(repo, fac: str | None = None) -> dict:
    rows = repo.query("LINEAGE")
    if fac:
        rows = [r for r in rows if r["facilityId"] == fac]
    return {"lineage": rows, "quarantine": repo.query("QUAR"), "duplicates": repo.query("DUP")}


def thermal(option: str | None = None) -> dict:
    ref = get_reference()
    t = ref.thermal
    out = {"shipment": {k: v for k, v in t.items() if k != "options"}, "options": {}}
    for key, o in t["options"].items():
        pts = engine.thermal_trajectory(t["lastReading"]["tempC"], t["ambientHourly"], t["tauHours"],
                                        o["delayHours"], ambient_offset=o["ambientOffset"])
        exc = engine.first_excursion(pts, t["limits"]["minC"], t["limits"]["maxC"])
        out["options"][key] = {**o, "trajectory": pts, "firstExcursionHours": exc,
                               "endTempC": pts[-1]["tempC"], "withinLimits": exc is None}
    out["label"] = "SIMULATION · uncalibrated model" if not t["calibrated"] else "Calibrated"
    out["note"] = ("A forecast cannot decide whether a batch is usable. Excursions route to a quality "
                   "reviewer and the batch stays on hold until a disposition is recorded.")
    return out


# ------------------------------------------------------------------ seed
def seed_items() -> list[dict]:
    ref = get_reference()
    res = ingest(ref.reports, ref.catalogue, ref.fac)
    items = []
    for p in res["positions"]:
        items.append({"pk": f"FAC#{p['facilityId']}", "sk": f"POS#{p['productId']}#{p['lotId']}",
                      "gsi1pk": f"PROD#{p['productId']}", "gsi1sk": f"FAC#{p['facilityId']}#{p['lotId']}",
                      "version": 1, **p})
    for l in res["lineage"]:
        items.append({"pk": "LINEAGE", "sk": l["eventId"], **l})
    for q in res["quarantine"]:
        items.append({"pk": "QUAR", "sk": q["eventId"], **q})
    for d in res["duplicates"]:
        items.append({"pk": "DUP", "sk": d["eventId"], **d})
    items.append({"pk": "META", "sk": "SNAPSHOT", "counter": 42,
                  "transformVersion": res["transformVersion"], "seededAt": dt.datetime.now(dt.timezone.utc).isoformat()})
    return items
