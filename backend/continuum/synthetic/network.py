"""Deterministic, lazy India simulation. Geography is public. Operations are fictional."""
from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import defaultdict
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).parent
AS_OF = "2026-12-18T08:00:00+05:30"
DATE = date.fromisoformat(AS_OF[:10])
DAYS = 1095
START = DATE - timedelta(days=DAYS)
SEED = 42
VERSION = "india-lgd-20261208-v1"
TIERS = {
    # national count, active product count, minimum per district
    "hospital": (3000, 360, 2),
    "community": (9000, 160, 3),
    "clinic": (18000, 60, 5),
}
REGIONS = {
    "north": "1 2 3 4 5 6 7 37", "west": "8 24 27 30 38",
    "central": "22 23", "plains": "9 10 20", "east": "19 21 35",
    "northeast": "11 12 13 14 15 16 17 18", "deccan": "28 29 36",
    "south": "31 32 33 34",
}
REGION = {s: k for k, v in REGIONS.items() for s in v.split()}
SUPPLIERS = 200
ISLANDS = {"31", "35"}
COMPACT_PRODUCTS = ["AMX500", "PCM500", "ORS", "INSR", "PCV", "MRVAC"]


def number(*parts):
    """Entity-local seed so parallel workers and retries produce identical records."""
    raw = "|".join(map(str, (SEED, *parts))).encode()
    return int.from_bytes(hashlib.blake2b(raw, digest_size=8).digest(), "big")


def _csv(name):
    metadata = json.loads((ROOT / "geography.json").read_text(encoding="utf8"))
    text = (ROOT / name).read_text(encoding="utf8")
    if hashlib.sha256(text.encode()).hexdigest() != metadata["checksums"][name]:
        raise ValueError(f"Changed geographical release: {name}")
    return list(csv.DictReader(io.StringIO(text)))


def _allocate(weights, size, minimum):
    """Largest-remainder apportionment with exact national totals and a district floor."""
    total = sum(weights.values())
    remaining = size - minimum * len(weights)
    if remaining < 0:
        raise ValueError("District minimum exceeds national capacity")
    shares = {d: divmod(remaining * w, total) for d, w in weights.items()}
    extras = remaining - sum(q for q, r in shares.values())
    winners = set(sorted(shares, key=lambda d: (-shares[d][1], int(d)))[:extras])
    return {d: minimum + q + int(d in winners) for d, (q, _) in shares.items()}


@lru_cache(maxsize=1)
def directory():
    centers = {r["districtCode"]: r for r in _csv("centers.csv")}
    anchors = json.loads((ROOT / "geography.json").read_text(encoding="utf8"))["syntheticAnchors"]
    centers.update({d: {"lat": lat, "lon": lon} for d, (lat, lon) in anchors.items()})
    states = {}
    district_map = {}
    weights = {}
    areas = defaultdict(list)
    for r in _csv("lgd_20261208.csv"):
        d, s = r["districtCode"], r["stateCode"]
        if d in district_map or s not in REGION:
            raise ValueError("Inconsistent district directory")
        center = centers[d]
        profile = ("island" if s in ISLANDS else "mountain" if s in {"1", "2", "5", "11", "12", "37"}
                   else "urban" if number(d, "profile") % 4 == 0 else "rural")
        weights[d] = {"urban": 5, "rural": 3, "mountain": 2, "island": 1}[profile] + number(d) % 3
        areas[s].append(d)
        states.setdefault(s, {"stateCode": s, "name": r["stateName"], "hubId": f"HUB-{s}",
                              "region": REGION[s]})
        district_map[d] = {"districtCode": d, "name": r["name"], "stateCode": s,
                           "lat": float(center["lat"]), "lon": float(center["lon"]),
                           "profile": profile, "storeId": f"STORE-{d}", "syntheticAnchor": d in anchors}
    sizes = {t: _allocate(weights, total, floor) for t, (total, _, floor) in TIERS.items()}
    for d, row in district_map.items():
        row["tiers"] = {t: v[d] for t, v in sizes.items()}
        row["facilities"] = sum(row["tiers"].values())
    for s, state in states.items():
        members = [district_map[d] for d in areas[s]]
        state["districts"] = len(members)
        state["facilities"] = sum(r["facilities"] for r in members)
        for k in ("lat", "lon"):
            state[k] = round(mean(r[k] for r in members), 5)
    if set(states) != set(REGION):
        raise ValueError("Jurisdiction directory does not match supply regions")
    return states, district_map, areas


def districts(state_code):
    _, rows, areas = directory()
    s = str(state_code)
    if s not in areas:
        raise ValueError("Unknown state code")
    return [dict(rows[d], tiers=rows[d]["tiers"].copy())
            for d in sorted(areas[s], key=lambda d: rows[d]["name"])]


def district(code):
    row = directory()[1].get(str(code))
    if not row:
        raise ValueError("Unknown district code")
    return row


def _site(row, index):
    d = row["districtCode"]
    if not 1 <= index <= row["facilities"]:
        raise ValueError("Unknown facility")
    ordinal = index
    for tier, n in row["tiers"].items():
        if ordinal <= n:
            break
        ordinal -= n
    fid = f"FAC-{d}-{index:03}"
    def offset(key):
        return round(row[key] + (number(fid, key) % 201 - 100) / 5000, 5)
    label = {"clinic": "Clinic", "hospital": "Referral Hospital", "community": "Community Centre"}[tier]
    return {"facilityId": fid, "name": f"{row['name']} · {label} {ordinal:02}",
            "districtCode": d, "stateCode": row["stateCode"], "type": tier,
            "assortmentSize": TIERS[tier][1], "lat": offset("lat"), "lon": offset("lon"),
            "ownerId": f"ORG-{d}", "storeId": row["storeId"], "profile": row["profile"]}


def facility(facility_id):
    parts = str(facility_id).split("-")
    if len(parts) != 3 or parts[0] != "FAC" or not parts[2].isdigit() or len(parts[2]) != 3:
        raise ValueError("Unknown facility")
    result = _site(district(parts[1]), int(parts[2]))
    if result["facilityId"] != facility_id:
        raise ValueError("Unknown facility")
    return result


def facilities(district_code):
    row = district(district_code)
    return [_site(row, i) for i in range(1, 1 + row["facilities"])]


def compact_facilities(district_code):
    """Two referral hospitals and a clinic with stable, national identities."""
    row = district(district_code)
    return [_site(row, i) for i in (1, 2, row["facilities"])]


@lru_cache(maxsize=1)
def catalogue():
    existing = json.loads((ROOT.parent / "fixtures" / "products.json").read_text(encoding="utf8"))
    items = [{**r, "unit": r["formulation"], "unitsPerPack": 1} for r in existing]
    families = [
        "Sterile gauze", "Dressing", "Adhesive tape", "Exam glove", "Face shield", "Protective gown",
        "Specimen tube", "Transport medium", "Buffered reagent", "Calibration control", "Lab test strip",
        "Surgical mask", "Absorbent pad", "Sterile swab", "Surgical drape", "Waste container",
        "Eye protection", "Thermal pouch", "Cold pack", "Filter cartridge",
    ]
    for family, name in enumerate(families):
        for variant in range(1, 25):
            pid = f"SIM{family+1:02}{variant:02}"
            items.append({"productId": pid, "name": name, "label": f"{name} · type {variant:02}",
                          "storage": "cold" if family in (7, 8, 9, 18) else "ambient",
                          "unitCostInr": (50 + number(pid) % 20000) / 100, "unit": "each",
                          "unitsPerPack": (1, 5, 10, 20)[variant % 4], "respiratory": False})
    if len(items) != 500 or len({x["productId"] for x in items}) != len(items):
        raise ValueError("Product catalogue was changed without a new release")
    for i, product in enumerate(items):
        product["supplierId"] = f"SUP-{1+i % SUPPLIERS:03}"
        if product["productId"] == "INSR":
            product["supplierId"] = "SUP-007"
    return tuple(items)


def assortment(site):
    # All sites have a common core. Larger tiers carry a superset in their district.
    items = catalogue()
    first = number(site["districtCode"], "range") % 480
    return items[:20] + tuple(items[20 + (first+i) % 480] for i in range(site["assortmentSize"]-20))


def products(facility_id=None):
    rows = catalogue() if facility_id is None else assortment(facility(facility_id))
    return [p.copy() for p in rows]


def product_at(site, pid):
    for product in assortment(site):
        if pid == product["productId"]:
            return product
    raise ValueError("Product outside facility assortment")


def district_store(d):
    row = district(d)
    return {"facilityId": row["storeId"], "districtCode": str(d), "stateCode": row["stateCode"],
            "name": row["name"] + " · District Store", "type": "store",
            "lat": row["lat"], "lon": row["lon"]}


def _lane(src, dest, mode, minutes, capacity):
    lid = f"LN-{src}-{dest}"
    return {"segmentId": lid, "from": src, "to": dest, "minutes": minutes,
            "p90Minutes": minutes + minutes // 2, "capacity": capacity, "mode": mode,
            "coldCapable": True, "serviceDays": [1, 4] if mode == "ferry" else [1, 2, 3, 4, 5, 6, 7]}


def local_lanes(site):
    """Directed supply, reverse logistics, cross-facility and alternate hub lanes."""
    d, dst = site["districtCode"], site["facilityId"]
    row = district(d)
    slot = int(dst.rsplit("-", 1)[1])
    delay = 30 + number(dst, "travel") % 100
    mode = "ferry" if site["profile"] == "island" else "road"
    # Capacity covers all line items on the consolidation run, not one SKU.
    yield _lane(row["storeId"], dst, mode, delay, 350000)
    yield _lane(dst, row["storeId"], mode, delay, 500000)
    # Both nearest institutions are different sites. At least one is a hospital for every destination.
    first = 1 if slot != 1 else 2
    second = 1 + slot % row["facilities"]
    if second == first:
        second = 1 + second % row["facilities"]
    for neighbor in (first, second):
        yield _lane(f"FAC-{d}-{neighbor:03}", dst, "last-mile", 15 + (neighbor * 13 + delay) % 90, 4000)
    yield _lane(f"HUB-{row['stateCode']}", dst, "air" if mode == "ferry" else "road", 240 + delay, 25000)


def lanes():
    states, rows, _ = directory()
    regions = tuple(REGIONS)
    for n in range(1, SUPPLIERS+1):
        yield _lane(f"SUP-{n:03}", f"DEPOT-{regions[(n-1) % len(regions)]}", "road", 300, 100000)
    yield _lane("SUP-007", "DEPOT-east", "road", 720, 30000)
    for i, name in enumerate(regions):
        yield _lane(f"DEPOT-{name}", f"DEPOT-{regions[(i+1) % len(regions)]}", "rail", 1080, 300000)
    for state in states.values():
        dep, hub = f"DEPOT-{state['region']}", state["hubId"]
        mode = "coastal" if state["stateCode"] in ISLANDS else "rail"
        yield _lane(dep, hub, mode, 900, 180000)
        yield _lane(hub, dep, mode, 900, 120000)
    for row in rows.values():
        hub, store = f"HUB-{row['stateCode']}", row["storeId"]
        yield _lane(hub, store, "road", 360, 60000)
        yield _lane(store, hub, "road", 360, 30000)
        for site in facilities(row["districtCode"]):
            yield from local_lanes(site)
