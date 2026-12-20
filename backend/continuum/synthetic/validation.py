"""Fail closed before publication. These checks do not trust generated aggregates."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta
import hashlib
import json

from . import overview
from .network import (AS_OF, ROOT, SEED, START, SUPPLIERS, TIERS, REGIONS, assortment, catalogue,
                      directory, facilities, lanes)
from .scenarios import bulletins, corridor, scenarios


def check(valid, message):
    if not valid:
        raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def rolling_origins():
    """No labels cross partitions. A cutoff's input must also pass the ingestion-time filter."""
    day = 0
    for name, length in (("development", 730), ("calibration", 182), ("evaluation", 183)):
        start, end = day, day + length
        for horizon in (7, 14, 28):
            for i in range(max(35, start), end - horizon + 1, 7):
                yield {"split": name, "cutoff": (START + timedelta(days=i)).isoformat() + "T08:00:00+05:30",
                       "horizon": horizon, "targetStart": (START + timedelta(days=i)).isoformat(),
                       "targetEnd": (START + timedelta(days=i+horizon-1)).isoformat()}
        day = end


def validate_custody(trace):
    """Rebuild physical holdings from events and match all holders including transport."""
    balances, transit, arrived = Counter(), {}, set()
    legs = {leg["shipmentId"]: leg for leg in trace["legs"]}
    check(len(legs) == len(trace["legs"]), "Duplicate shipment")
    events = set()
    previous = ""
    for row in trace["events"]:
        check(previous <= row["at"] <= AS_OF, "Invalid event chronology")
        previous = row["at"]
        check(row["eventId"] not in events and row["batchId"] == trace["batchId"], "Invalid event identity")
        events.add(row["eventId"])
        kind, qty, sid = row["kind"], row["units"], row.get("shipmentId")
        check(type(qty) is int and qty > 0, "Invalid quantity")
        if sid:
            check(sid in legs and legs[sid]["units"] == qty, "Unlinked event")
        if kind == "RELEASED":
            balances[row["facilityId"]] += qty
        elif kind == "DISPATCHED":
            src = row["facilityId"]
            check(src == legs[sid]["from"] and qty <= balances[src], "Unearned dispatch")
            check(sid not in transit and sid not in arrived, "Repeated dispatch")
            transit[sid] = qty
            balances[src] -= qty
        elif kind == "RECEIVED":
            check(transit.pop(sid, None) == qty and row["facilityId"] == legs[sid]["to"], "Invalid receipt")
            arrived.add(sid)
            balances[row["facilityId"]] += qty
        elif kind == "QA_HOLD":
            check(sid in arrived and balances[row["facilityId"]] >= qty, "Hold before receipt")
    check(set(legs) == set(transit) | arrived, "Unaccounted shipment")
    terminal = Counter()
    for row in trace["locations"]:
        sid = row["shipmentId"]
        check(row["facilityId"] == legs[sid]["to"] and row["units"] == legs[sid]["units"],
              "Shipment destination mismatch")
        if row["status"] == "IN_TRANSIT":
            check(transit.pop(sid, None) == row["units"], "Unaccounted transit")
        else:
            check(row["status"] in ("HELD", "AVAILABLE"), "Invalid batch state")
            terminal[row["facilityId"]] += row["units"]
        check(row["allocatable"] == (row["status"] == "AVAILABLE" and not trace["recalled"]),
              "Blocked stock available")
    check(not transit and balances == terminal, "Unbalanced custody")
    quantities = Counter()
    for row in trace["locations"]:
        quantities[row["status"]] += row["units"]
    expected = (0, 7500, 2500) if trace["recalled"] else (6000, 1500, 2500)
    check(tuple(quantities[k] for k in ("AVAILABLE", "HELD", "IN_TRANSIT")) == expected, "Wrong split")
    check(sum(quantities.values()) == trace["totalUnits"] == 10000, "Lost batch units")
    check((trace["availableUnits"], trace["heldUnits"], trace["inTransitUnits"]) == expected,
          "Summary differs from custody ledger")


def validate_observation(row, previous=None):
    check(row["opening"] + row["received"] == row["onHand"] + row["actualIssued"] + row["returned"],
          "Unbalanced stock movement")
    check(row["available"] + row["held"] + row["reserved"] == row["onHand"], "Unbalanced availability")
    check(row["actualIssued"] + row["unmet"] == row["latentDemand"], "Demand mismatch")
    check(min(row[k] for k in ("available", "held", "reserved", "actualIssued", "returned", "unmet")) >= 0,
          "Negative inventory")
    check(row["received"] <= row["ordered"] and row["expiry"] > row["date"], "Invalid receipt or expiry")
    if previous:
        check(row["opening"] == previous["onHand"], "Missing stock movement")
        if row["lotId"] == previous["lotId"]:
            check(row["expiry"] == previous["expiry"], "Lot expiry changed")
        else:
            check(row["returned"] == previous["onHand"], "Missing batch return")
    if row["quality"] == "missing":
        check(all(row[k] is None for k in ("reportedAt", "ingestedAt", "unitsIssued", "stockout")),
              "Missing report leakage")
    else:
        check(row["reportedAt"] <= row["ingestedAt"] <= AS_OF, "Future observations")
        check(row["unitsIssued"] == row["actualIssued"], "Incorrect reported quantity")


def validate_network():
    counts = overview()["counts"]
    states, rows, _ = directory()
    tiers = Counter()
    suppliers = {f"SUP-{i:03}" for i in range(1, SUPPLIERS+1)}
    nodes = suppliers | {f"DEPOT-{r}" for r in REGIONS} | {s["hubId"] for s in states.values()}
    skus = {p["productId"] for p in catalogue()}
    check(len(skus) == 500 and all(p["supplierId"] in suppliers for p in catalogue()), "Invalid supplier")
    active, stocked = 0, set()
    for row in rows.values():
        sites = facilities(row["districtCode"])
        check(sites and 6 <= row["lat"] <= 38 and 67 <= row["lon"] <= 98, "Unmapped district")
        nodes.add(row["storeId"])
        for site in sites:
            fid = site["facilityId"]
            check(fid not in nodes, "Repeated facility")
            nodes.add(fid)
            tiers[site["type"]] += 1
            ids = {p["productId"] for p in assortment(site)}
            check(len(ids) == site["assortmentSize"] and ids <= skus, "Invalid assortment")
            active += len(ids)
            stocked.update(ids)
    check(tiers == {k: v[0] for k, v in TIERS.items()} and stocked == skus, "Incomplete service coverage")
    check(active == counts["activeSeries"], "Active pair count mismatch")
    adjacent = defaultdict(set)
    n = 0
    trace = corridor()
    required = {(l["from"], l["to"]): l for l in trace["legs"]}
    for lane in lanes():
        a, b = lane["from"], lane["to"]
        check(a in nodes and b in nodes and a != b and b not in adjacent[a], "Orphan or repeated lane")
        check(lane["minutes"] > 0 and lane["capacity"] > 0 and lane["coldCapable"], "Unsupported lane")
        adjacent[a].add(b)
        n += 1
        if (a, b) in required:
            leg = required.pop((a, b))
            check(leg["units"] <= lane["capacity"] and leg["segmentId"] == lane["segmentId"],
                  "Unapproved movement")
    check(n == counts["lanes"] and not required, "Missing connection")
    # Each supplier must enter the regional ring. All products can then reach all service sites.
    depots = {f"DEPOT-{k}" for k in REGIONS}
    check(all(adjacent[s] & depots for s in suppliers), "Supplier has no route")
    for origin in depots:
        reached, stack = {origin}, [origin]
        while stack:
            node = stack.pop()
            for dest in adjacent[node] & depots - reached:
                reached.add(dest)
                stack.append(dest)
        check(depots <= reached, "Disconnected depot")
    reached, stack = set(depots), list(depots)
    while stack:
        for dest in adjacent[stack.pop()]:
            if dest not in reached:
                reached.add(dest)
                stack.append(dest)
    check(reached | suppliers == nodes, "Unreachable service location")
    validate_custody(trace)
    validate_custody(corridor(True))
    pack = json.loads((ROOT / "scenarios.json").read_text(encoding="utf8"))
    check(pack["seed"] == SEED and pack["clock"] == AS_OF, "Scenario pack mismatch")
    for scenario in scenarios():
        check(set(scenario["targetIds"]) <= nodes | {trace["batchId"]}, "Missing scenario target")
        notes = bulletins(scenario["scenarioId"])
        check(bool(notes) and all(n["targetId"] in scenario["targetIds"] for n in notes),
              "Missing or unscoped bulletin")
    return {"status": "validated", "nodes": len(nodes), "lanes": n, "facilities": sum(tiers.values()),
            "districts": len(rows), "activeSeries": active, "catalogueHash": digest(catalogue()),
            "scenarioPackHash": digest(pack), "corridorHash": digest(trace),
            "geographyHash": digest(json.loads((ROOT / "geography.json").read_text(encoding="utf8")))}
