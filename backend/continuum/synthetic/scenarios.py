"""Reviewed, fictional scenario pack and a custody ledger projected into linked objects."""
from __future__ import annotations

import json
from datetime import datetime, timedelta

from .network import AS_OF, ROOT, VERSION, facility

BATCH = "B-OD-20261213"
PRODUCT = "INSR"
TOTAL = 10000


def scenarios():
    return json.loads((ROOT / "scenarios.json").read_text(encoding="utf8"))["scenarios"]


def _time(day, hour):
    return f"2026-12-{day:02}T{hour:02}:00:00+05:30"


def bulletins(scenario_id, as_of=AS_OF):
    """Apply both publication and ingestion cutoffs before resolving supersessions."""
    if scenario_id not in {s["scenarioId"] for s in scenarios()}:
        raise ValueError("Unknown scenario")
    cutoff = datetime.fromisoformat(as_of)
    if cutoff.utcoffset() is None or cutoff > datetime.fromisoformat(AS_OF):
        raise ValueError("Unsupported bulletin cutoff")
    items = []
    def note(scenario, key, kind, target, text, day=16, hour=9, *, supersedes=None, lag=1, lang="en"):
        if scenario != scenario_id:
            return
        at = datetime.fromisoformat(_time(day, hour))
        ingested = at + timedelta(hours=lag)
        if at > cutoff or ingested > cutoff:
            return
        items.append({"bulletinId": key, "kind": kind, "scenarioId": scenario, "targetId": target,
                      "text": text, "language": lang, "synthetic": True,
                      "publishedAt": at.isoformat(), "ingestedAt": ingested.isoformat(),
                      "supersedes": supersedes})
    note("odisha-cyclone", "OD-1", "transport", "STORE-355",
         "Cyclone advisory. Coastal road access may delay the Jagatsinghapur delivery by two days.", 15)
    note("odisha-cyclone", "OD-2", "demand", "FAC-369-001",
         "Puri outreach is scheduled for 19–22 December. Expect higher demand at Referral Hospital 01.", 16)
    note("odisha-cyclone", "OD-3", "quality", BATCH,
         "Tag OD-06 stopped reporting on the second Puri consignment. Segregate that package for review.", 17, 14)
    note("snow-07", "JK-1", "transport", "STORE-1", "Snow delays the Banihal corridor by four days.")
    note("snow-07", "JK-2", "demand", "FAC-1-001", "Respiratory attendances have risen this week.", 17)
    note("assam-flood", "AS-1", "transport", "STORE-618", "Flooding has closed the primary bridge.")
    note("assam-flood", "AS-2", "demand", "FAC-618-001",
         "Three clinics will refer visitors to the hospital for four days starting 19 December.")
    note("western-interruption", "W-1", "supply", "SUP-002",
         "The western plant has paused dispatch. Stock is constrained across three jurisdictions.")
    note("island-resupply", "IS-1", "transport", "HUB-35", "The next sailing is cancelled. Air slots are limited.")
    note("heat-telemetry", "HT-1", "quality", "HUB-8", "Cold-room telemetry is incomplete. Review required.")
    note("notice-correction", "NC-1", "demand", "FAC-618-001", "Outreach will run for ten days from 19 December.")
    note("notice-correction", "NC-2", "demand", "FAC-618-001",
         "Correction. Outreach will run for four days from 19 December.", 17, supersedes="NC-1")
    note("notice-correction", "NC-3", "demand", "FAC-618-001",
         "Correction. Outreach will run for four days from 19 December.", 17, 11)
    note("notice-correction", "NC-4", "demand", "FAC-618-001",
         "सुधार। शिविर 19 दिसंबर से चार दिन चलेगा।", 17, 14, lang="hi")
    note("notice-correction", "NC-5", "demand", "FAC-618-001",
         "The event has been cancelled.", 18, 6, lag=4)
    replaced = {r["supersedes"] for r in items}
    seen = set()
    for row in items:
        identity = (row["targetId"], row["text"])
        row["status"] = ("superseded" if row["bulletinId"] in replaced else "duplicate" if identity in seen
                         else "translation" if row["language"] != "en" else "active")
        row["eligibleForSteering"] = row["status"] == "active" and row["kind"] == "demand"
        seen.add(identity)
    return items


# Dispatch day/hour, arrival day/hour, source, destination, quantity, arrival condition.
_ROUTE = (
    (13, 6, 13, 19, "SUP-007", "DEPOT-east", 10000, "AVAILABLE"),
    (14, 1, 14, 18, "DEPOT-east", "HUB-21", 10000, "AVAILABLE"),
    (15, 4, 15, 12, "HUB-21", "STORE-369", 7500, "AVAILABLE"),
    (15, 6, 15, 14, "HUB-21", "STORE-355", 2500, "AVAILABLE"),
    (16, 6, 16, 12, "STORE-369", "FAC-369-001", 6000, "AVAILABLE"),
    (17, 9, 17, 16, "STORE-369", "FAC-369-002", 1500, "HELD"),
    (17, 12, None, None, "STORE-355", "FAC-355-001", 2500, "IN_TRANSIT"),
)


def corridor(recalled=False):
    if type(recalled) is not bool:
        raise ValueError("recalled must be boolean")
    names = {"SUP-007": "Hyderabad · Plant 07", "DEPOT-east": "Eastern regional depot",
             "HUB-21": "Bhubaneswar · Odisha Hub", "STORE-369": "Puri · District Store",
             "STORE-355": "Jagatsinghapur · District Store"}
    legs, locations = [], []
    events = [{"kind": "RELEASED", "at": _time(13, 5), "facilityId": "SUP-007", "units": TOTAL}]
    for n, (day, hour, arrive, at, src, dest, units, status) in enumerate(_ROUTE, start=1):
        sid = f"SHP-OD-{n:02}"
        target = facility(dest) if dest.startswith("FAC-") else None
        if target:
            names[dest] = target["name"]
        leg = {"shipmentId": sid, "orderId": f"PO-OD-{n:02}", "packageId": f"PKG-OD-{n:02}",
               "deviceId": f"TAG-OD-{n:02}", "from": src, "to": dest,
               "fromName": names[src], "toName": names[dest], "units": units,
               "segmentId": f"LN-{src}-{dest}", "batchId": BATCH, "productId": PRODUCT,
               "dispatchedAt": _time(day, hour), "receivedAt": _time(arrive, at) if arrive else None,
               "status": "RECEIVED" if arrive else "IN_TRANSIT"}
        legs.append(leg)
        events.append({"kind": "DISPATCHED", "at": leg["dispatchedAt"], "facilityId": src,
                       "shipmentId": sid, "units": units})
        if arrive:
            events.append({"kind": "RECEIVED", "at": leg["receivedAt"], "facilityId": dest,
                           "shipmentId": sid, "units": units, "condition": status})
        if target:
            locations.append({"facilityId": dest, "name": names[dest], "stateCode": target["stateCode"],
                              "districtCode": target["districtCode"], "lat": target["lat"], "lon": target["lon"],
                              "shipmentId": sid, "units": units, "status": "HELD" if recalled and arrive else status,
                              "custodianId": dest if arrive else f"CARRIER-{sid}",
                              "allocatable": status == "AVAILABLE" and not recalled, "recalled": recalled})
    events.append({"kind": "SENSOR_GAP", "at": _time(17, 13), "deviceId": "TAG-OD-06",
                   "shipmentId": "SHP-OD-06", "units": 1500})
    events.append({"kind": "QA_HOLD", "at": _time(17, 16), "caseId": "QA-OD-06",
                   "shipmentId": "SHP-OD-06", "facilityId": "FAC-369-002", "units": 1500})
    if recalled:
        events.append({"kind": "RECALL", "at": AS_OF, "units": TOTAL, "caseId": "RECALL-OD-01"})
    events.sort(key=lambda event: event["at"])
    for n, event in enumerate(events):
        event.update(eventId=f"EV-OD-{n:03}", batchId=BATCH)
    def quantity(status):
        return sum(x["units"] for x in locations if x["status"] == status)
    return {"datasetId": VERSION, "asOf": AS_OF, "synthetic": True, "scenarioId": "odisha-cyclone",
            "batchId": BATCH, "productId": PRODUCT, "expiry": "2027-09-30", "totalUnits": TOTAL,
            "availableUnits": quantity("AVAILABLE"), "heldUnits": quantity("HELD"),
            "inTransitUnits": quantity("IN_TRANSIT"), "recalled": recalled,
            "recalledUnits": TOTAL if recalled else 0, "locations": locations, "legs": legs,
            "bulletins": bulletins("odisha-cyclone"), "events": events}
