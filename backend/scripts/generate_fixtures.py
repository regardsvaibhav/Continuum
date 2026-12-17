"""Generate the synthetic Kashmir network used by the Continuum demo.

Everything here is invented. Town names and approximate coordinates are used
for geography only; no facility, stock level or health figure is real.

Run:  python backend/scripts/generate_fixtures.py
"""
from __future__ import annotations

import csv
import datetime as dt
import gzip
import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "backend" / "continuum" / "fixtures"
EVID = ROOT / "data" / "evidence"
FIX.mkdir(parents=True, exist_ok=True)
EVID.mkdir(parents=True, exist_ok=True)

rng = random.Random(42)
SNAPSHOT_DATE = dt.date(2026, 12, 18)  # planning starts at the start of this day
HISTORY_DAYS = 365
RECENT_DAYS = 35

# ---------------------------------------------------------------- districts
DISTRICTS = {
    "ANT": "Anantnag", "KUL": "Kulgam", "SHO": "Shopian", "PUL": "Pulwama",
    "SGR": "Srinagar", "BUD": "Budgam", "GAN": "Ganderbal", "BAR": "Baramulla",
    "BAN": "Bandipora", "KUP": "Kupwara",
}
TOWNS = {
    "ANT": [("A", "Kokernag", 33.584, 75.307), ("B", "Anantnag", 33.730, 75.150), ("C", "Pahalgam", 34.016, 75.315)],
    "KUL": [("1", "Kulgam", 33.645, 75.019), ("2", "Qazigund", 33.590, 75.165), ("3", "Yaripora", 33.690, 74.980)],
    "SHO": [("1", "Shopian", 33.720, 74.830), ("2", "Zainapora", 33.750, 74.910), ("3", "Keller", 33.660, 74.790)],
    "PUL": [("1", "Pulwama", 33.874, 74.899), ("2", "Tral", 33.930, 75.110), ("3", "Pampore", 34.020, 74.930)],
    "SGR": [("1", "Srinagar", 34.083, 74.797), ("2", "Hazratbal", 34.130, 74.840), ("3", "Batamaloo", 34.065, 74.780)],
    "BUD": [("1", "Budgam", 34.020, 74.720), ("2", "Chadoora", 33.950, 74.790), ("3", "Beerwah", 34.010, 74.590)],
    "GAN": [("1", "Ganderbal", 34.230, 74.780), ("2", "Kangan", 34.260, 74.900), ("3", "Sonamarg", 34.300, 75.290)],
    "BAR": [("1", "Baramulla", 34.200, 74.340), ("2", "Sopore", 34.300, 74.470), ("3", "Uri", 34.080, 74.030)],
    "BAN": [("1", "Bandipora", 34.420, 74.650), ("2", "Sumbal", 34.230, 74.650), ("3", "Gurez", 34.630, 74.840)],
    "KUP": [("1", "Kupwara", 34.530, 74.250), ("2", "Handwara", 34.400, 74.280), ("3", "Tangdhar", 34.490, 73.920)],
}
SCALE = {"1": 1.0, "2": 0.6, "3": 0.35, "A": 1.0, "B": 0.6, "C": 0.45}

# ---------------------------------------------------------------- products
PRODUCTS = [
    # id, name, strength, formulation, storage, base daily use at scale 1, unit cost (INR), respiratory
    ("AMX500", "Amoxicillin", "500 mg", "capsule", "ambient", 400, 2.1, True),
    ("PCM500", "Paracetamol", "500 mg", "tablet", "ambient", 900, 0.4, True),
    ("ORS", "Oral rehydration salts", "20.5 g", "sachet", "ambient", 120, 4.5, False),
    ("SAL100", "Salbutamol", "100 mcg", "inhaler", "ambient", 25, 110.0, True),
    ("AZI500", "Azithromycin", "500 mg", "tablet", "ambient", 80, 9.0, True),
    ("CTX1G", "Ceftriaxone", "1 g", "injection vial", "ambient", 60, 28.0, True),
    ("DEX4", "Dexamethasone", "4 mg/ml", "injection ampoule", "ambient", 30, 6.0, False),
    ("INSR", "Insulin regular", "100 IU/ml", "vial", "cold", 12, 145.0, False),
    ("OXY10", "Oxytocin", "10 IU", "injection ampoule", "cold", 15, 12.0, False),
    ("MRVAC", "Measles-rubella vaccine", "10-dose", "vial", "cold", 20, 160.0, False),
    ("PCV", "Pneumococcal conjugate vaccine", "4-dose", "vial", "cold", 18, 420.0, True),
    ("NS500", "Sodium chloride 0.9%", "500 ml", "infusion bottle", "ambient", 140, 22.0, False),
    ("RL500", "Ringer lactate", "500 ml", "infusion bottle", "ambient", 90, 24.0, False),
    ("MET500", "Metformin", "500 mg", "tablet", "ambient", 300, 0.9, False),
    ("AML5", "Amlodipine", "5 mg", "tablet", "ambient", 200, 0.6, False),
    ("IFA", "Iron and folic acid", "60 mg + 0.5 mg", "tablet", "ambient", 350, 0.3, False),
    ("ZNC20", "Zinc", "20 mg", "dispersible tablet", "ambient", 60, 1.1, False),
    ("SYR5", "AD syringe", "5 ml", "syringe", "ambient", 250, 3.2, False),
    ("GLV", "Examination gloves", "medium", "pair", "ambient", 300, 4.0, False),
    ("BUD05", "Budesonide", "0.5 mg/2 ml", "nebuliser respule", "ambient", 40, 18.0, True),
]
P = "AMX500"

# ---------------------------------------------------------------- facilities
facilities = []
for d, towns in TOWNS.items():
    for code, town, lat, lon in towns:
        fid = f"{d}-{code}"
        if d == "ANT":
            name = f"Hospital {code} · {town}"
        else:
            name = f"{town} Hospital"
        facilities.append({
            "facilityId": fid, "name": name, "town": town, "type": "hospital",
            "district": d, "districtName": DISTRICTS[d], "lat": lat, "lon": lon,
            "scale": SCALE[code],
        })
WAREHOUSES = [
    ("WH-JMU", "Central Medical Store · Jammu", "Jammu", None, 32.730, 74.860, "central"),
    ("WH-SGR", "Regional Store · Srinagar", "Srinagar", "SGR", 34.060, 74.820, "regional"),
    ("WH-ANT", "District Store · Anantnag", "Anantnag", "ANT", 33.745, 75.135, "district"),
    ("WH-BAR", "District Store · Baramulla", "Baramulla", "BAR", 34.190, 74.360, "district"),
    ("WH-KUP", "District Store · Kupwara", "Kupwara", "KUP", 34.520, 74.265, "district"),
]
for wid, name, town, d, lat, lon, tier in WAREHOUSES:
    facilities.append({
        "facilityId": wid, "name": name, "town": town, "type": "warehouse", "tier": tier,
        "district": d, "districtName": DISTRICTS.get(d, "Jammu"), "lat": lat, "lon": lon, "scale": 0,
    })
FAC = {f["facilityId"]: f for f in facilities}
HOSPITALS = [f for f in facilities if f["type"] == "hospital"]

# ---------------------------------------------------------------- road segments
SEGMENTS = [
    {"segmentId": "NH44-BANIHAL", "name": "NH-44 Jammu – Banihal – Qazigund",
     "path": [[32.730, 74.860], [33.050, 75.120], [33.250, 75.230], [33.430, 75.190], [33.590, 75.165]],
     "source": "Synthetic traffic advisory", "reportedAt": "2026-12-18T05:30:00+05:30",
     "note": "Fresh snowfall near the Navyug tunnel approaches; one-way convoys expected."},
    {"segmentId": "NH44-VALLEY", "name": "NH-44 Qazigund – Srinagar",
     "path": [[33.590, 75.165], [33.730, 75.150], [33.874, 74.899], [34.060, 74.820]],
     "source": "Synthetic traffic advisory", "reportedAt": "2026-12-18T05:30:00+05:30", "note": "Open, slippery."},
    {"segmentId": "LIDDER", "name": "Anantnag – Pahalgam road (Lidder valley)",
     "path": [[33.730, 75.150], [33.860, 75.250], [34.016, 75.315]],
     "source": "Synthetic district road report", "reportedAt": "2026-12-18T06:10:00+05:30",
     "note": "Snow clearance crews deployed; closure possible after 14:00."},
    {"segmentId": "KOKERNAG-LINK", "name": "Anantnag – Kokernag road",
     "path": [[33.730, 75.150], [33.650, 75.240], [33.584, 75.307]],
     "source": "Synthetic district road report", "reportedAt": "2026-12-18T06:10:00+05:30", "note": "Open."},
    {"segmentId": "RAZDAN-PASS", "name": "Bandipora – Gurez (Razdan pass)",
     "path": [[34.420, 74.650], [34.530, 74.720], [34.630, 74.840]],
     "source": "Synthetic traffic advisory", "reportedAt": "2026-12-18T05:30:00+05:30", "note": "Seasonal closure likely."},
    {"segmentId": "SADHNA-PASS", "name": "Kupwara – Tangdhar (Sadhna pass)",
     "path": [[34.530, 74.250], [34.520, 74.080], [34.490, 73.920]],
     "source": "Synthetic traffic advisory", "reportedAt": "2026-12-18T05:30:00+05:30", "note": "Seasonal closure likely."},
]
PASS_OF = {"BAN-3": "RAZDAN-PASS", "KUP-3": "SADHNA-PASS", "ANT-C": "LIDDER"}


def hav_km(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, [a["lat"], a["lon"], b["lat"], b["lon"]])
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


# ---------------------------------------------------------------- transfer links
links = []


def add_link(src, dst, minutes=None, segments=None, mode="road"):
    a, b = FAC[src], FAC[dst]
    km = hav_km(a, b)
    if minutes is None:
        minutes = int(round(km * 1.5 / 32 * 60 / 5.0) * 5) + 20  # winding roads + loading
    segs = list(segments or [])
    for f in (src, dst):
        if f in PASS_OF and PASS_OF[f] not in segs:
            segs.append(PASS_OF[f])
    links.append({"from": src, "to": dst, "minutes": minutes, "km": round(km * 1.5, 1),
                  "segments": segs, "mode": mode, "costPerUnitKm": 0.002})


for dst in HOSPITALS:
    d = dst["district"]
    for src in HOSPITALS:
        if src["district"] == d and src["facilityId"] != dst["facilityId"]:
            add_link(src["facilityId"], dst["facilityId"], segments=[f"LOCAL-{d}"])
    if FAC.get(f"WH-{d}"):
        add_link(f"WH-{d}", dst["facilityId"], segments=[f"LOCAL-{d}"])
    add_link("WH-SGR", dst["facilityId"], segments=["NH44-VALLEY"] if d in ("ANT", "KUL", "SHO", "PUL") else [])
    links.append({"from": "WH-JMU", "to": dst["facilityId"], "minutes": None, "km": None,
                  "segments": ["NH44-BANIHAL"], "mode": "scheduled", "costPerUnitKm": 0})

# The demo pair from the design specification.
for l in links:
    pair = (l["from"], l["to"])
    if pair in (("ANT-B", "ANT-A"), ("ANT-A", "ANT-B")):
        l["minutes"], l["km"], l["segments"] = 45, 24.0, ["KOKERNAG-LINK"]
    if pair in (("ANT-C", "ANT-A"), ("ANT-A", "ANT-C")):
        l["minutes"], l["km"], l["segments"] = 90, 66.0, ["LIDDER", "KOKERNAG-LINK"]
    if pair == ("WH-ANT", "ANT-A"):
        l["minutes"], l["km"], l["segments"] = 50, 26.0, ["KOKERNAG-LINK"]
    if pair == ("WH-SGR", "ANT-A"):
        l["minutes"], l["km"], l["segments"] = 150, 88.0, ["NH44-VALLEY", "KOKERNAG-LINK"]

# ---------------------------------------------------------------- consumption history
start = SNAPSHOT_DATE - dt.timedelta(days=HISTORY_DAYS)


def season(day: dt.date, respiratory: bool) -> float:
    # peak in mid January, trough in July
    phase = math.cos(2 * math.pi * ((day - dt.date(day.year, 1, 15)).days / 365.0))
    return 1 + (0.30 if respiratory else 0.06) * phase


history = {}  # (fac, prod) -> list of HISTORY_DAYS ints
stockout_days = {}
for f in HOSPITALS:
    for pid, _n, _s, _f, _st, base, _c, resp in PRODUCTS:
        series = []
        for i in range(HISTORY_DAYS):
            day = start + dt.timedelta(days=i)
            mu = base * f["scale"] * season(day, resp) * (0.97 if day.weekday() == 6 else 1.0)
            series.append(max(0, int(round(rng.gauss(mu, mu * 0.12)))))
        history[(f["facilityId"], pid)] = series


def force_recent(fid, pid, last7_total, prior_daily):
    s = history[(fid, pid)]
    for i in range(HISTORY_DAYS - RECENT_DAYS, HISTORY_DAYS - 7):
        s[i] = max(0, int(round(rng.gauss(prior_daily, prior_daily * 0.06))))
    vals = [int(round(rng.gauss(last7_total / 7, last7_total / 7 * 0.05))) for _ in range(7)]
    vals[-1] += last7_total - sum(vals)
    s[-7:] = vals


force_recent("ANT-A", P, 3500, 420)   # usual 500 a day (seven-day average)
force_recent("ANT-B", P, 600, 80)     # B protects 600 issues over a seven-day horizon
force_recent("ANT-C", P, 700, 95)     # C protects 700
# Tangdhar ran out of amoxicillin twice last fortnight: low recorded issues hide unmet demand.
s = history[("KUP-3", P)]
for k in (-12, -11, -5):
    s[k] = 0
stockout_days[f"KUP-3|{P}"] = [(SNAPSHOT_DATE + dt.timedelta(days=k)).isoformat() for k in (-12, -11, -5)]

recent = {f"{fid}|{pid}": v[-RECENT_DAYS:] for (fid, pid), v in history.items()}

with gzip.open(EVID / "issues_12_months.csv.gz", "wt", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["date", "facilityId", "productId", "unitsIssued"])
    for (fid, pid), v in sorted(history.items()):
        for i, units in enumerate(v):
            w.writerow([(start + dt.timedelta(days=i)).isoformat(), fid, pid, units])


def avg7(fid, pid):
    return sum(history[(fid, pid)][-7:]) / 7


# ---------------------------------------------------------------- surveillance (district aggregates)
surveillance = []
for d in DISTRICTS:
    base_ari = rng.randint(900, 2200)
    for w in range(8, 0, -1):
        week_end = SNAPSHOT_DATE - dt.timedelta(days=7 * (w - 1) + 1)
        growth = 1 + 0.04 * (8 - w)
        if d == "ANT" and w == 1:
            growth *= 1.5
        surveillance.append({
            "district": d, "weekEnding": week_end.isoformat(),
            "ariCases": int(base_ari * growth * rng.uniform(0.95, 1.05)),
            "opdVisits": int(base_ari * 6.5 * (1 + 0.02 * (8 - w)) * rng.uniform(0.97, 1.03)),
            "source": "Synthetic district surveillance aggregate",
        })

# ---------------------------------------------------------------- scheduled deliveries (10 trucks)
shipments = []
for n, d in enumerate(DISTRICTS, start=1):
    eta = 3 if d == "ANT" else rng.choice([2, 3, 3, 4, 5, 6])
    stops = []
    for f in [h for h in HOSPITALS if h["district"] == d]:
        segs = ["NH44-BANIHAL"] + (["NH44-VALLEY"] if d not in ("KUL",) else [])
        if f["facilityId"] in PASS_OF:
            segs.append(PASS_OF[f["facilityId"]])
        lines = []
        for pid, *_rest in PRODUCTS:
            qty = int(math.ceil(avg7(f["facilityId"], pid) * 7 / 50.0) * 50)
            lines.append({"productId": pid, "units": qty})
        if f["facilityId"] == "ANT-A":
            for ln in lines:
                if ln["productId"] == P:
                    ln["units"] = 4000
        stops.append({"facilityId": f["facilityId"], "etaDays": eta + (1 if f["facilityId"] in PASS_OF else 0),
                      "segments": segs, "lines": lines})
    shipments.append({"shipmentId": f"SH-{n:02d}", "from": "WH-JMU", "district": d,
                      "vehicle": "insulated truck", "stops": stops})

# Shipment twin: SH-07 carries cold-chain stock for Baramulla in passive cold boxes.
ambient = [-2.0, -3.5, -4.5, -5.5, -6.5, -7.0, -7.0, -6.5, -5.0, -3.0, -1.0, 0.5, 1.5]
thermal = {
    "shipmentId": "SH-07", "deviceId": "TAG-4471", "packaging": "Passive insulated cold box, 48 h rating",
    "refrigeration": "none (passive)", "position": {"lat": 33.430, "lon": 75.190, "label": "Held near Banihal"},
    "lastReading": {"time": "2026-12-18T05:40:00+05:30", "tempC": 5.1},
    "tauHours": 14.0, "limits": {"minC": 2.0, "maxC": 8.0},
    "ambientHourly": ambient, "products": ["INSR", "MRVAC", "PCV"], "cargoValueInr": 1860000,
    "options": {
        "wait": {"label": "Wait at Banihal for the convoy (8 h)", "delayHours": 8, "ambientOffset": 0.0},
        "divert": {"label": "Divert to authorised cold store · Ramban (1.5 h)", "delayHours": 1.5,
                   "ambientOffset": 1.5, "destination": "Ramban cold store (authorised, 2–8 °C)"},
    },
    "calibrated": False,
}

ETA_OF = {st["facilityId"]: st["etaDays"] for sh in shipments for st in sh["stops"]}

# ---------------------------------------------------------------- stock positions (raw facility reports)
def lot_id():
    return f"L{rng.randint(30, 99)}{rng.choice('ABCDEFGHJK')}"


def expiry(min_months=4, max_months=24):
    days = rng.randint(min_months * 30, max_months * 30)
    return (SNAPSHOT_DATE + dt.timedelta(days=days)).isoformat()


reports = []  # raw stock snapshot events, as a facility system would send them
reserves = {}
event_n = 2000


def report(fid, local_code, packs, lot, exp, *, held=0, hold_reason=None, committed=0, event_id=None, note=None):
    global event_n
    event_n += 1
    reports.append({
        "eventId": event_id or f"E-{event_n}", "facilityId": fid, "localCode": local_code,
        "packs": packs, "lotId": lot, "expiry": exp, "heldPacks": held, "holdReason": hold_reason,
        "committedUnits": committed, "reportedAt": "2026-12-18T05:00:00+05:30", "sourceSystem": "facility-stock-feed",
        **({"note": note} if note else {}),
    })


for f in HOSPITALS:
    for pid, *_r in PRODUCTS:
        fid = f["facilityId"]
        if fid in ("ANT-A", "ANT-B", "ANT-C") and pid == P:
            continue
        daily = avg7(fid, pid)
        eta = ETA_OF[fid]
        cover = rng.uniform(eta + 1.5, eta + 10.0)
        total = int(round(daily * cover / 10.0) * 10)
        reserves[f"{fid}|{pid}"] = int(math.ceil(daily * 2 / 10.0) * 10)
        if total >= 200 and rng.random() < 0.45:
            first = int(round(total * rng.uniform(0.3, 0.7) / 10.0) * 10)
            report(fid, pid, first, lot_id(), expiry())
            report(fid, pid, total - first, lot_id(), expiry())
        else:
            report(fid, pid, total, lot_id(), expiry())

# Demo positions from the specification.
report("ANT-A", P, 3000, "L03", "2027-09-30")
report("ANT-A", P, 2000, "L05", "2027-05-31")
reserves[f"ANT-A|{P}"] = 1000
report("ANT-B", "RX17", 120, "L17", "2027-08-31", committed=200, event_id="E-1001",
       note="Facility B counts amoxicillin in cartons of 20 under local code RX17")
report("ANT-B", "RX17", 120, "L17", "2027-08-31", committed=200, event_id="E-1001",
       note="Duplicate delivery of the same event")
reserves[f"ANT-B|{P}"] = 400
report("ANT-C", P, 4500, "L22", "2027-11-30")
reserves[f"ANT-C|{P}"] = 800
report("WH-ANT", P, 1500, "L09", "2027-06-30", held=1500, hold_reason="QA review: water damage in transit")
report("WH-ANT", P, 300, "L11", "2026-12-21")
report("WH-SGR", P, 0, "L14", "2027-10-31")
report("WH-JMU", P, 40000, "L40", "2028-01-31")
reserves[f"WH-ANT|{P}"] = 0
reserves[f"WH-SGR|{P}"] = 0
report("BAR-2", "RX99", 40, "L71", "2027-04-30", event_id="E-1002",
       note="Unknown local code: no approved pack conversion")

for wid in ("WH-JMU", "WH-SGR", "WH-ANT", "WH-BAR", "WH-KUP"):
    for pid, _n, _s, _f, _st, base, *_r in PRODUCTS:
        if pid == P and wid in ("WH-JMU", "WH-SGR", "WH-ANT"):
            continue
        mult = 60 if wid == "WH-JMU" else 12
        report(wid, pid, int(base * mult), lot_id(), expiry(6, 30))
        reserves.setdefault(f"{wid}|{pid}", int(base * 2))

catalogue = {pid: {"productId": pid, "unitsPerPack": 1, "packName": "unit"} for pid, *_r in PRODUCTS}
catalogue["RX17"] = {"productId": P, "unitsPerPack": 20, "packName": "carton of 20",
                     "approvedBy": "District formulary committee (synthetic)"}

products = [{"productId": pid, "name": n, "strength": s, "formulation": fo, "storage": st,
             "unitCostInr": c, "respiratory": resp, "label": f"{n} {s} {fo}"}
            for pid, n, s, fo, st, _b, c, resp in PRODUCTS]

officers = [
    {"officerId": "officer.anantnag", "name": "District Supply Officer · Anantnag", "district": "ANT", "role": "officer"},
    {"officerId": "planner.anantnag", "name": "Supply Planner · Anantnag", "district": "ANT", "role": "planner"},
    {"officerId": "officer.baramulla", "name": "District Supply Officer · Baramulla", "district": "BAR", "role": "officer"},
]

meta = {
    "snapshotDate": SNAPSHOT_DATE.isoformat(), "planningStart": "2026-12-18T00:00:00+05:30",
    "generatedBy": "backend/scripts/generate_fixtures.py", "seed": 42, "synthetic": True,
    "forecastModel": "avg7-v1", "transformVersion": "ingest-v1",
}


def dump(name, obj):
    (FIX / name).write_text(json.dumps(obj, indent=1), encoding="utf-8")


dump("meta.json", meta)
dump("facilities.json", facilities)
dump("products.json", products)
dump("segments.json", SEGMENTS)
dump("links.json", links)
dump("recent_issues.json", {"days": RECENT_DAYS, "endDate": (SNAPSHOT_DATE - dt.timedelta(days=1)).isoformat(),
                             "series": recent, "stockoutDays": stockout_days})
dump("surveillance.json", surveillance)
dump("shipments.json", shipments)
dump("thermal.json", thermal)
dump("stock_reports.json", reports)
dump("catalogue.json", catalogue)
dump("reserves.json", reserves)
dump("officers.json", officers)
print(f"facilities={len(facilities)} products={len(products)} links={len(links)} reports={len(reports)} "
      f"shipments={len(shipments)}")
