"""Standardise and validate raw facility stock reports.

Prototype stand-in for the Glue stage: maps local codes to products, converts
packs to base units, ignores repeated event IDs and quarantines rows that
cannot be converted. Every position keeps a lineage record.
"""
from __future__ import annotations

TRANSFORM_VERSION = "ingest-v1"


def ingest(reports: list[dict], catalogue: dict, facilities: dict) -> dict:
    seen = set()
    positions = {}
    lineage = []
    quarantine = []
    duplicates = []
    for r in reports:
        eid = r["eventId"]
        if eid in seen:
            duplicates.append({"eventId": eid, "facilityId": r["facilityId"], "reason": "duplicate_event_id",
                               "ignoredUnits": None})
            continue
        seen.add(eid)
        problems = []
        if r["facilityId"] not in facilities:
            problems.append("unknown_facility")
        if r.get("packs") is None or r["packs"] < 0:
            problems.append("negative_or_missing_quantity")
        conv = catalogue.get(r["localCode"])
        if conv is None:
            problems.append("missing_pack_conversion")
        if problems:
            quarantine.append({"eventId": eid, "facilityId": r["facilityId"], "localCode": r["localCode"],
                               "packs": r["packs"], "reasons": problems, "owner": "district-data-steward",
                               "state": "OPEN", "note": r.get("note")})
            continue
        units = int(r["packs"]) * int(conv["unitsPerPack"])
        held = int(r.get("heldPacks") or 0) * int(conv["unitsPerPack"])
        committed = int(r.get("committedUnits") or 0)
        key = (r["facilityId"], conv["productId"], r["lotId"])
        pos = positions.setdefault(key, {
            "facilityId": r["facilityId"], "productId": conv["productId"], "lotId": r["lotId"],
            "expiry": r["expiry"], "onHand": 0, "reserved": 0, "held": 0, "holdReason": None,
            "sourceEvents": [],
        })
        pos["onHand"] += units
        pos["reserved"] += committed
        pos["held"] += held
        pos["holdReason"] = r.get("holdReason") or pos["holdReason"]
        pos["sourceEvents"].append(eid)
        lineage.append({
            "eventId": eid, "facilityId": r["facilityId"], "localCode": r["localCode"], "packs": r["packs"],
            "packName": conv["packName"], "unitsPerPack": conv["unitsPerPack"], "productId": conv["productId"],
            "lotId": r["lotId"], "units": units, "committedUnits": committed, "heldUnits": held,
            "transformVersion": TRANSFORM_VERSION, "reportedAt": r["reportedAt"], "note": r.get("note"),
        })
    for p in positions.values():
        p["available"] = p["onHand"] - p["reserved"] - p["held"]
    for d in duplicates:
        first = next((l for l in lineage if l["eventId"] == d["eventId"]), None)
        d["ignoredUnits"] = first["units"] if first else None
    return {"positions": list(positions.values()), "lineage": lineage, "quarantine": quarantine,
            "duplicates": duplicates, "transformVersion": TRANSFORM_VERSION}
