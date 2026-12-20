"""Bounded-memory shard writer. A manifest is the final publication marker."""
from __future__ import annotations

import gzip
import hashlib
import json
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

from . import overview
from .network import (AS_OF, COMPACT_PRODUCTS, DAYS, VERSION, assortment, catalogue, compact_facilities,
                      directory, district_store, facilities, lanes, local_lanes, number)
from .scenarios import bulletins, corridor, scenarios
from .simulation import DATES, VISIBLE, _series, _stock
from .validation import check, digest, rolling_origins, validate_network, validate_observation


def _canonical(row):
    return (json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


class _Table:
    """Keep nullable types stable across Parquet batches even when the first batch is all null."""
    def __init__(self, path, fmt):
        self.path = path
        self.fmt = fmt
        self.writer = None
        self.rows = []
        self.schema = None
        self.hash = hashlib.sha256()
        self.count = 0

    def add(self, row):
        data = _canonical(row)
        self.hash.update(data)
        self.count += 1
        if not self.path:
            return
        if self.fmt == "jsonl":
            if not self.writer:
                self.writer = self.path.open("xb")
            self.writer.write(data)
            return
        self.rows.append(row)
        if len(self.rows) >= 8192:
            self.flush()

    def flush(self):
        if not self.rows:
            return
        import pyarrow as pa
        import pyarrow.parquet as pq
        if self.writer is None:
            inferred = pa.Table.from_pylist(self.rows).schema
            nullable = {"stockout": pa.bool_(), "unitsIssued": pa.int64(), "temperatureC": pa.float64()}
            self.schema = pa.schema([(k, nullable.get(k, pa.string() if pa.types.is_null(t) else t))
                                     for k, t in zip(inferred.names, inferred.types)])
            self.writer = pq.ParquetWriter(self.path, self.schema, compression="zstd")
        self.writer.write_table(pa.Table.from_pylist(self.rows, schema=self.schema))
        self.rows.clear()

    def close(self):
        try:
            self.flush()
        finally:
            if self.writer:
                self.writer.close()

    def summary(self):
        return {"rows": self.count, "contentSha256": self.hash.hexdigest()}


def _telemetry(days, shard, count, full):
    """Fifteen-minute cold-store signals. Missing signals stay null."""
    districts = list(directory()[1].values())
    for device in range(shard, 2000 if full else 2, count):
        target = districts[device % len(districts)]["storeId"]
        for day in range(DAYS-days, DAYS):
            seed = number(device, day)
            for slot in range(96):
                gap = seed % 47 == 0 and 15 <= slot < 22
                excursion = seed % 89 == 0 and 55 <= slot < 61
                temp = round(4 + ((seed + 11*slot) % 150)/100 + 6*excursion, 2)
                yield {"deviceId": f"TAG-{device:04}", "facilityId": target,
                       "time": f"{DATES[day]}T{slot//4:02}:{(slot%4)*15:02}:00+05:30",
                       "temperatureC": None if gap else temp,
                       "state": "missing" if gap else "review" if excursion else "normal"}


def _movement_lines(row, district_id, site):
    """Movement lines identify both custody endpoints. Inventory truth is stored separately."""
    sid = row["shipmentId"]
    for reverse, qty in ((False, row["ordered"]), (True, row["returned"])):
        if not qty:
            continue
        src, dst = site["storeId"], site["facilityId"]
        if reverse:
            src, dst = dst, src
        movement = f"RET-{src}-{row['date']}" if reverse else sid
        accepted = qty if reverse else row["received"]
        yield {"orderId": f"PO-{movement}", "shipmentId": movement,
               "lineId": f"{movement}-{row['productId']}", "districtCode": district_id,
               "productId": row["productId"], "lotId": row["returnLot"] if reverse else row["lotId"],
               "segmentId": f"LN-{src}-{dst}", "from": src, "to": dst,
               "ordered": qty, "received": accepted,
               "status": "RETURNED" if reverse else "RECEIVED" if accepted else "CANCELLED",
               "dispatchedAt": row["date"] + ("T06:00:00+05:30" if reverse else "T10:00:00+05:30") if accepted else None,
               "receivedAt": row["date"] + ("T09:00:00+05:30" if reverse else "T17:00:00+05:30") if accepted else None}


def _write_json(path, value):
    with path.open("xb") as out:
        out.write(_canonical(value))


def generate(profile="sample", days=None, shard_index=0, shard_count=1, output=None, truth_output=None,
             fmt="jsonl", telemetry=False):
    """Validate and materialize a deterministic shard. Without output, hash records in memory."""
    windows = {"sample": 35, "coverage": 7, "compact": 90, "full": DAYS}
    check(profile in windows, "Unknown workload")
    if days is None:
        days = windows[profile]
    compact = profile == "compact"
    check(fmt in ("jsonl", "parquet"), "Unsupported format")
    check(type(days) is int and 1 <= days <= DAYS, "Invalid history window")
    _, districts, _ = directory()
    ids = ["369", "355"] if profile == "sample" else list(districts)
    check(1 <= shard_count <= len(ids) and 0 <= shard_index < shard_count, "Invalid shard")
    ids = ids[shard_index::shard_count]
    root = Path(output).resolve() if output else None
    truth = Path(truth_output).resolve() if truth_output else None
    if truth:
        check(root and root != truth and root not in truth.parents and truth not in root.parents,
              "Use separate non-overlapping public and restricted output directories")
    for path in (root, truth):
        if path:
            check(not path.exists(), "Choose a new directory. Existing runs are immutable.")
    if fmt == "parquet" and root:
        import pyarrow.parquet  # fail before touching the destination
    verified = validate_network()
    for path in (root, truth):
        if path:
            path.mkdir(parents=True)
    if compact and root:
        (root / "history").mkdir()
    tables = {}
    coverage = Counter()
    quality = Counter()
    history_files = {}
    items = {p["productId"]: p for p in catalogue()}
    compact_products = [items[key] for key in COMPACT_PRODUCTS]
    with ExitStack() as stack:
        def add(name, row, restricted=False):
            if name not in tables:
                directory_path = truth if restricted else root
                path = directory_path / f"{name}.{fmt}" if directory_path else None
                tables[name] = _Table(path, fmt)
                stack.callback(tables[name].close)
            tables[name].add(row)

        if profile == "full" and shard_index == 0:
            for lane in lanes():
                if "FAC-" not in lane["from"] and "FAC-" not in lane["to"]:
                    add("lanes", lane)
        for d in ids:
            coverage["districts"] += 1
            sites = facilities(d)
            cache = {}
            if compact:
                sites = compact_facilities(d)
                store = district_store(d)
                members = {store["facilityId"]} | {s["facilityId"] for s in sites}
                for p in compact_products:
                    add("store_positions", {**_stock(store, p), "productId": p["productId"], "asOf": AS_OF})
            if profile == "sample":
                sites = sites[:2]
            elif profile == "coverage":
                sites = sites[:1]
            for site in sites:
                coverage["facilities"] += 1
                add("facilities", site)
                links = list(local_lanes(site))
                if profile == "full":
                    for lane in links:
                        add("lanes", lane)
                if compact:
                    for lane in links:
                        if lane["from"] in members and lane["to"] in members:
                            add("lanes", lane)
                products = assortment(site)
                if compact:
                    products = compact_products
                elif profile == "coverage":
                    products = products[:1]
                elif profile == "sample":
                    products = products[:8]
                load = Counter()
                for product in products:
                    coverage["series"] += 1
                    previous = None
                    series = []
                    for row in _series(site, product, days):
                        validate_observation(row, previous)
                        previous = row
                        quality[row["quality"]] += 1
                        observation = {k: row[k] for k in VISIBLE}
                        add("observations", observation)
                        if compact:
                            series.append(observation)
                        if truth:
                            add("truth", row, restricted=True)
                        for movement in _movement_lines(row, d, site):
                            add("movements", movement)
                            load[movement["shipmentId"]] += movement["received"]
                    if compact:
                        cache[f"{site['facilityId']}|{product['productId']}"] = series
                    add("positions", {**{k: previous[k] for k in (
                        "facilityId", "productId", "lotId", "expiry", "onHand", "held", "reserved", "available")},
                        "asOf": AS_OF, "sourceEvent": previous["eventId"]})
                for sid, total in load.items():
                    capacity = links[1 if sid.startswith("RET-") else 0]["capacity"]
                    check(total <= capacity, f"Shipment {sid} exceeds capacity")
                    coverage["returns" if sid.startswith("RET-") else "shipmentSchedules"] += 1
            if compact:
                check(len(cache) == 18 and all(len(rows) == days for rows in cache.values()),
                      "Incomplete compact history")
                data = gzip.compress(_canonical(cache), compresslevel=5, mtime=0)
                key = f"history/{d}.json.gz"
                history_files[key] = hashlib.sha256(data).hexdigest()
                if root:
                    (root / key).write_bytes(data)
        if telemetry:
            for signal in _telemetry(days, shard_index, shard_count, profile == "full"):
                add("telemetry", signal)
    check(tables["observations"].count == coverage["series"] * days, "Incomplete partition")
    pack = {"overview": overview(), "trace": corridor(), "products": compact_products if compact else catalogue(),
            "bulletins": [b for sc in scenarios() for b in bulletins(sc["scenarioId"])],
            "districts": [districts[d] for d in ids]}
    manifest = {"datasetId": VERSION, "asOf": AS_OF, "synthetic": True, "profile": profile,
                "shardIndex": shard_index, "shardCount": shard_count, "districtCodes": ids,
                "days": days, "format": fmt, "coverage": dict(coverage), "reportQuality": dict(quality),
                "network": verified, "referenceHash": digest(pack),
                "tables": {n: v.summary() for n, v in tables.items() if n != "truth"}}
    if compact:
        manifest.update(historyFiles=history_files, productIds=COMPACT_PRODUCTS)
    if truth:
        _write_json(truth / "manifest.json", {"datasetId": VERSION, "shardIndex": shard_index,
                    "shardCount": shard_count, "truth": tables["truth"].summary(),
                    "publicManifestHash": digest(manifest), "origins": list(rolling_origins())})
    if root:
        _write_json(root / "reference.json", pack)
        _write_json(root / "manifest.json", manifest)
    return manifest


def verify(root, *, deep=True):
    """Reopen an exported release, including optional compact caches, without access to truth."""
    root = Path(root)
    raw = (root / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    check(manifest["datasetId"] == VERSION and manifest["synthetic"] is True, "Unexpected release")
    reference = json.loads((root / "reference.json").read_bytes())
    check(digest(reference) == manifest["referenceHash"], "Reference checksum mismatch")
    fmt = manifest["format"]
    check(fmt in ("jsonl", "parquet"), "Unknown file format")
    check(manifest["tables"].keys() <= {"facilities", "positions", "store_positions", "observations",
                                       "movements", "lanes", "telemetry"}, "Unexpected public table")
    for name, table in manifest["tables"].items():
        path = root / f"{name}.{fmt}"
        sha = hashlib.sha256()
        count = 0
        if fmt == "jsonl":
            with path.open("rb") as f:
                for line in f:
                    count += 1
                    sha.update(line)
        else:
            import pyarrow.parquet as pq
            with pq.ParquetFile(path) as parquet:
                for batch in parquet.iter_batches(batch_size=8192):
                    count += len(batch)
                    if deep:
                        for row in batch.to_pylist():
                            sha.update(_canonical(row))
        check(count == table["rows"], f"Wrong {name} row count")
        if deep or fmt == "jsonl":
            check(sha.hexdigest() == table["contentSha256"], f"Wrong {name} checksum")
    if manifest["profile"] == "compact":
        cache_hashes = manifest["historyFiles"]
        codes = manifest["districtCodes"]
        check(len(cache_hashes) == len(codes), "Incomplete history cache")
        for d in codes:
            keys = [f"{s['facilityId']}|{pid}" for s in compact_facilities(d) for pid in COMPACT_PRODUCTS]
            key = f"history/{d}.json.gz"
            data = (root / key).read_bytes()
            check(hashlib.sha256(data).hexdigest() == cache_hashes[key], "Invalid history checksum")
            cache = json.loads(gzip.decompress(data))
            check(set(cache) == set(keys) and all(len(r) == manifest["days"] for r in cache.values()),
                  "Incomplete history series")
    return {"verified": True, "manifestSha256": hashlib.sha256(raw).hexdigest(),
            "rows": {n: v["rows"] for n, v in manifest["tables"].items()},
            "historyFiles": len(manifest.get("historyFiles", {})),
            "checkedTableHashes": deep or fmt == "jsonl"}
