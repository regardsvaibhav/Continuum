"""Facility-SKU simulation with a bounded replay window and a separate hidden truth stream."""
from __future__ import annotations

import math
from datetime import timedelta

from .network import (
    AS_OF, COMPACT_PRODUCTS, DAYS, START, VERSION, compact_facilities, district_store, facility,
    local_lanes, number, product_at,
)

# A physical lot is rotated every four weeks. Remaining units are explicitly returned.
CYCLE = 28
DATES = tuple((START + timedelta(days=i)).isoformat() for i in range(DAYS + CYCLE + 1))
SEASON = tuple(math.cos(2 * math.pi * (i - 30) / 365.25) for i in range(DAYS))
TIER = {"clinic": 12, "community": 35, "hospital": 100}
BASE = {"AMX500": 425, "PCM500": 850, "ORS": 110, "INSR": 15, "PCV": 18, "MRVAC": 20}


def _base(site, product):
    pid = product["productId"]
    daily = BASE.get(pid, 4 + number(pid, "use") % 120)
    return max(1, round(daily * TIER[site["type"]] * (75 + number(site["facilityId"]) % 56) / 10000))


def _lot(site_id, pid, start):
    return f"B-{site_id}-{pid}-{DATES[start]}", (START + timedelta(days=start+180)).isoformat()


def _shipment(site_id, i):
    return f"SHP-{site_id}-{DATES[i]}"


def _offset(fid):
    return number(fid, "cadence") % 7


def _restock(i, offset):
    return (i + offset) % 7 in (0, 3)


def _planned(seed, day, daily, pack):
    # This is a scheduled quantity and cannot depend on a future realized shortage.
    cover = 3 + ((seed + 13 * day) % 3)
    return ((daily * cover + pack - 1) // pack) * pack


def _series(site, product, days):
    """Return an internal ledger. Warm up from the last lot exchange before the requested window."""
    if type(days) is not int or not 1 <= days <= DAYS:
        raise ValueError(f"days must be an integer from 1 to {DAYS}")
    fid, pid = site["facilityId"], product["productId"]
    base, offset = _base(site, product), _offset(fid)
    seed = number(fid, pid)
    pack = product["unitsPerPack"]
    first = DAYS - days
    # Include the preceding cycle if a return takes place on the first requested day.
    start = max(0, first - (first + offset) % CYCLE - CYCLE)
    on_hand = held = reserved = 0
    lot_id = expiry = None
    for i in range(start, DAYS):
        d = DATES[i]
        phase = (i + offset) % CYCLE
        opening = on_hand
        returned, prior_lot = 0, None
        if not phase or lot_id is None:
            returned, prior_lot = on_hand, lot_id
            on_hand = held = reserved = 0
            lot_id, expiry = _lot(fid, pid, i)
        # One stream per series, indexed by time. No RNG state traverses partition boundaries.
        random_day = (seed + i * 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
        random_day = ((random_day ^ (random_day >> 30)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
        random_day ^= random_day >> 27
        planned = _planned(seed, i, base, pack) if _restock(i, offset) else 0
        if i == 0 and not planned:
            planned = _planned(seed, i, base, pack)  # opening receipt
        disrupted = (
            (site["stateCode"] in ("1", "37") and i >= DAYS - 5)
            or (site["stateCode"] == "21" and i >= DAYS - 3)
            or (site["stateCode"] == "18" and 915 <= i < 922)
        )
        delayed = bool(planned and ((random_day % 53 == 0) or (disrupted and seed % 3 == 0)))
        received = 0 if delayed else planned
        on_hand += received
        if received:
            if product["storage"] == "cold" and (random_day >> 10) % 71 == 0:
                held += received
            elif not phase and seed % 11 == 0:
                reserved = min(received, base)
        # A district-level shock can correlate products. Transport delays never directly alter demand.
        factor = 1 + SEASON[i] * (0.28 if product.get("respiratory") else 0.05)
        if site["stateCode"] in ("1", "37") and i >= DAYS - 10 and product.get("respiratory"):
            factor *= 1.45
        if site["districtCode"] == "618" and 916 <= i < 920:
            factor *= 1.35 if site["type"] == "hospital" else 0.75
        if (i + 1) % 7 == 0:
            factor *= 0.82
        demand = max(0, round(base * factor * (72 + (random_day >> 13) % 57) / 100))
        if (random_day >> 23) % 89 == 0:
            demand = 0
        issued = min(demand, on_hand - held - reserved)
        on_hand -= issued
        if i < first:
            continue
        missing = (random_day >> 32) % 137 == 0
        late = (random_day >> 42) % 41 == 0
        report = d + "T21:00:00+05:30"
        ingested = (DATES[i+1] + "T10:00:00+05:30") if late else d + "T21:15:00+05:30"
        if missing or ingested > AS_OF:
            availability = "missing"
        else:
            availability = "censored" if demand > issued else "zero" if not issued else "observed"
        yield {
            "date": d, "eventId": f"ISS-{fid}-{pid}-{d}", "facilityId": fid, "productId": pid,
            "quality": availability, "unitsIssued": None if availability == "missing" else issued,
            "stockout": None if availability == "missing" else demand > issued,
            "reportedAt": None if availability == "missing" else report,
            "ingestedAt": None if availability == "missing" else ingested,
            "opening": opening, "returned": returned, "returnLot": prior_lot if returned else None,
            "received": received, "onHand": on_hand, "held": held, "reserved": reserved,
            "available": on_hand - held - reserved, "lotId": lot_id, "expiry": expiry,
            "shipmentId": _shipment(fid, i) if planned else None, "ordered": planned,
            "latentDemand": demand, "actualIssued": issued, "unmet": demand - issued,
        }


VISIBLE = ("date", "eventId", "facilityId", "productId", "quality", "unitsIssued",
           "stockout", "reportedAt", "ingestedAt")


def history(facility_id, product_id, days=35):
    site = facility(facility_id)
    product = product_at(site, product_id)
    return [{k: row[k] for k in VISIBLE} for row in _series(site, product, days)]


def _stock(site, product):
    fid, pid = site["facilityId"], product["productId"]
    if site["type"] == "store":
        daily = BASE.get(pid, 65)
        lot, expiry = _lot(fid, pid, DAYS-6)
        on_hand = daily * (12 + number(fid, pid) % 16)
        return {**site, "lotId": lot, "expiry": expiry, "available": on_hand, "onHand": on_hand,
                "held": 0, "reserved": 0, "reserve": 5 * daily, "dailyUse": 0, "etaDays": 5}
    series = list(_series(site, product, 7))
    stock = {k: series[-1][k] for k in ("lotId", "expiry", "onHand", "available", "reserved", "held")}
    use = [r["unitsIssued"] for r in series if r["quality"] in ("zero", "observed")]
    base = _base(site, product)
    daily = round(sum(use) / len(use), 2) if use else base
    nxt = next(i for i in range(DAYS, DAYS+7) if _restock(i, _offset(fid)))
    return {**site, **stock, "reserve": 2 * base, "dailyUse": daily, "etaDays": nxt - DAYS + 1,
            "deliveryUnits": _planned(number(fid, pid), nxt, base, product["unitsPerPack"]),
            "shipmentId": _shipment(fid, nxt), "deliveryDate": DATES[nxt]}


def position(facility_id, product_id):
    """Single as-of inventory, with the same source capacities wherever a donor appears."""
    site = facility(facility_id)
    product = product_at(site, product_id)
    donors = []
    for lane in local_lanes(site):
        if lane["to"] != facility_id or lane["from"].startswith("HUB-"):
            continue
        source = (district_store(site["districtCode"]) if lane["from"] == site["storeId"]
                  else facility(lane["from"]))
        if source["type"] != "store" and source["assortmentSize"] < site["assortmentSize"]:
            try:
                product_at(source, product_id)
            except ValueError:
                continue
        donors.append({**_stock(source, product),
                       **{k: lane[k] for k in ("minutes", "capacity", "segmentId", "mode")}})
    return {**_stock(site, product), "asOf": AS_OF, "datasetId": VERSION, "synthetic": True,
            "productId": product_id, "unit": product["unit"], "sources": donors}


def compact_position(facility_id, product_id):
    site = facility(facility_id)
    members = {s["facilityId"] for s in compact_facilities(site["districtCode"])}
    if facility_id not in members or product_id not in COMPACT_PRODUCTS:
        raise ValueError("Outside the compact dataset")
    stock = position(facility_id, product_id)
    members.add(site["storeId"])
    stock["sources"] = [s for s in stock["sources"] if s["facilityId"] in members]
    return stock
