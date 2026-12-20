"""Read-only reference data (versioned fixtures bundled with the code)."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from functools import lru_cache
from pathlib import Path

FIX = Path(__file__).resolve().parent / "fixtures"


def _load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


class Reference:
    def __init__(self):
        self.meta = _load("meta.json")
        self.facilities = _load("facilities.json")
        self.products = _load("products.json")
        self.segments = _load("segments.json")
        self.links = _load("links.json")
        rec = _load("recent_issues.json")
        self.recent = rec["series"]
        self.recent_end = rec["endDate"]
        self.stockouts = rec["stockoutDays"]
        self.surveillance = _load("surveillance.json")
        self.shipments = _load("shipments.json")
        self.thermal = _load("thermal.json")
        self.reports = _load("stock_reports.json")
        self.catalogue = _load("catalogue.json")
        self.reserves = _load("reserves.json")
        self.officers = {o["officerId"]: o for o in _load("officers.json")}
        self.fac = {f["facilityId"]: f for f in self.facilities}
        self.prod = {p["productId"]: p for p in self.products}
        self.seg = {s["segmentId"]: s for s in self.segments}
        for link in self.links:
            for segment in link["segments"]:
                if segment.startswith("LOCAL-"):
                    self.seg.setdefault(segment, {"segmentId": segment, "name": segment + " local access",
                                                  "source": "Synthetic local link"})
        self.links_to = {}
        for l in self.links:
            self.links_to.setdefault(l["to"], []).append(l)
        self.stop_of = {}
        for sh in self.shipments:
            for st in sh["stops"]:
                self.stop_of[st["facilityId"]] = (sh, st)
        self.snapshot_date = dt.date.fromisoformat(self.meta["snapshotDate"])

    # ------------------------------------------------------------ helpers
    def reserve(self, fac: str, prod: str) -> int:
        return int(self.reserves.get(f"{fac}|{prod}", 0))

    def series(self, fac: str, prod: str) -> list[int]:
        return self.recent.get(f"{fac}|{prod}", [])

    def resolve_facility(self, query: str) -> list[dict]:
        q = (query or "").strip().lower()
        if not q:
            return []
        exact = [f for f in self.facilities if f["facilityId"].lower() == q]
        if exact:
            return exact
        hits = [f for f in self.facilities
                if q in f["name"].lower() or q in f["town"].lower() or q == f"hospital {f['facilityId'][-1].lower()}"]
        if q.startswith("hospital ") and len(q) == 10:
            letter = q[-1].upper()
            hits = [f for f in self.facilities if f["facilityId"] == f"ANT-{letter}"] or hits
        return hits

    def resolve_product(self, query: str) -> list[dict]:
        q = (query or "").strip().lower()
        if not q:
            return []
        if q in ("p", "product p"):
            return [self.prod["AMX500"]]
        exact = [p for p in self.products if p["productId"].lower() == q]
        return exact or [p for p in self.products if q in p["label"].lower() or q in p["name"].lower()]

    def authorised_sources(self, dest: str) -> list[dict]:
        """Sources this facility may receive transfers from (link table)."""
        return self.links_to.get(dest, [])

    def surveillance_for(self, district: str) -> list[dict]:
        return [s for s in self.surveillance if s["district"] == district]


@lru_cache(maxsize=1)
def get_reference() -> Reference:
    return Reference()


def canonical_hash(obj) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]
