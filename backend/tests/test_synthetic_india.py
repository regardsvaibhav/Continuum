from __future__ import annotations

import copy
import gzip
import hashlib
import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from continuum import synthetic as india
from continuum.synthetic import batch, export
from continuum.synthetic.network import AS_OF, DAYS, ROOT, START, VERSION, product_at
from continuum.synthetic.simulation import _series
from continuum.synthetic.validation import (
    rolling_origins, validate_custody, validate_network, validate_observation,
)


@pytest.fixture(scope="module")
def verified():
    return validate_network()


def test_graph_covers_every_district_and_assortment(verified):
    counts = india.overview()["counts"]
    assert counts["jurisdictions"] == 36
    assert counts["districts"] == verified["districts"] == 790  # pinned LGD release only
    assert counts["facilities"] == verified["facilities"] == 30_000
    assert counts["activeSeries"] == verified["activeSeries"] == 3_600_000
    assert counts["dailyObservations"] == 3_942_000_000
    assert counts["lanes"] == verified["lanes"]
    assert counts["products"] == 500
    assert {r["stateCode"] for r in india.districts("21")} == {"21"}
    assert india.facilities("369")[0]["facilityId"] == "FAC-369-001"
    assert len(india.products("FAC-369-001")) == 360
    assert len(india.products(india.facilities("369")[-1]["facilityId"])) == 60


def test_non_assorted_ids_and_invalid_inputs_fail_closed():
    clinic = india.facilities(1)[-1]
    active = {p["productId"] for p in india.products(clinic["facilityId"])}
    absent = next(p["productId"] for p in india.products() if p["productId"] not in active)
    with pytest.raises(ValueError):
        india.history(clinic["facilityId"], absent)
    for value in ("FAC-369-000", "FAC-999-001", "FAC-369-1", "STORE-369"):
        with pytest.raises(ValueError):
            india.position(value, "INSR")
    for days in (0, DAYS+1, -1, 1.5, True):
        with pytest.raises(ValueError):
            india.history("FAC-369-001", "INSR", days)
    for func in (india.districts, india.facilities):
        with pytest.raises(ValueError):
            func("999")


@pytest.mark.parametrize("fid,sku", [
    ("FAC-369-001", "AMX500"), ("FAC-618-002", "INSR"), ("FAC-1-002", "PCM500"),
])
def test_daily_replay_matches_as_of_balance(fid, sku):
    site = india.facility(fid)
    rows = list(_series(site, product_at(site, sku), DAYS))
    assert len(rows) == DAYS
    assert list(_series(site, product_at(site, sku), 35)) == rows[-35:]
    public = india.history(fid, sku, days=DAYS)
    assert public[-35:] == india.history(fid, sku)
    assert "latentDemand" not in public[0] and "actualIssued" not in public[0]
    assert {r["quality"] for r in public} == {"observed", "missing", "censored", "zero"}
    for i, row in enumerate(rows):
        validate_observation(row, rows[i-1] if i else None)
        assert (date.fromisoformat(row["date"]) - START).days == i
    position = india.position(fid, sku)
    for field in ("lotId", "expiry", "onHand", "held", "reserved", "available"):
        assert rows[-1][field] == position[field]
    assert 2 <= len(position["sources"]) <= 3
    assert len({s["facilityId"] for s in position["sources"]}) == len(position["sources"])
    for source in position["sources"]:
        assert source["districtCode"] == site["districtCode"] and source["facilityId"] != fid
        assert source["onHand"] == source["reserved"] + source["held"] + source["available"]
        if source["type"] != "store":
            other = india.position(source["facilityId"], sku)
            assert (other["lotId"], other["available"]) == (source["lotId"], source["available"])


def test_custody_and_recall_cover_every_unit():
    for recalled in (False, True):
        trace = india.corridor(recalled)
        validate_custody(trace)
        assert trace["availableUnits"] == (0 if recalled else 6000)
        assert trace["heldUnits"] == (7500 if recalled else 1500)
        assert trace["inTransitUnits"] == 2500
        assert sum(r["units"] for r in trace["locations"]) == 10000
    corrupt = copy.deepcopy(trace)
    corrupt["events"][1]["units"] += 1
    with pytest.raises(ValueError):
        validate_custody(corrupt)
    assert not any(x["allocatable"] for x in india.corridor(True)["locations"])


def test_text_steering_uses_only_timely_relevant_notices():
    before = india.bulletins("notice-correction", "2026-12-17T09:30:00+05:30")
    assert [n["bulletinId"] for n in before if n["eligibleForSteering"]] == ["NC-1"]
    after = india.bulletins("notice-correction")
    assert [n["bulletinId"] for n in after if n["eligibleForSteering"]] == ["NC-2"]
    assert all(n["publishedAt"] <= n["ingestedAt"] <= AS_OF for n in after)
    assert {n["status"] for n in after} == {"superseded", "active", "translation", "duplicate"}
    assert [b["bulletinId"] for b in india.bulletins("odisha-cyclone") if b["eligibleForSteering"]] == ["OD-2"]


def test_only_forecast_windows_contained_in_one_partition():
    intervals = {"development": (0, 730), "calibration": (730, 912), "evaluation": (912, DAYS)}
    origins = list(rolling_origins())
    assert {(r["split"], r["horizon"]) for r in origins} == {
        (s, h) for s in intervals for h in (7, 14, 28)}
    for row in origins:
        lower, upper = intervals[row["split"]]
        assert lower <= (date.fromisoformat(row["targetStart"])-START).days
        assert (date.fromisoformat(row["targetEnd"])-START).days < upper


def test_replay_and_restricted_truth(verified, monkeypatch):
    monkeypatch.setattr(export, "validate_network", lambda: verified)
    with TemporaryDirectory(dir=ROOT) as tmp:
        public, truth = Path(tmp) / "public", Path(tmp) / "truth"
        with pytest.raises(ValueError):
            export.generate(output=public, truth_output=public/"truth")
        result = export.generate(output=public, truth_output=truth, telemetry=True)
        assert result == export.generate(telemetry=True)
        assert result["coverage"]["series"] == 32
        assert result["tables"]["telemetry"]["rows"] == 2 * 96 * 35
        assert "truth" not in result["tables"]
        assert "latentDemand" not in (public/"observations.jsonl").read_text()
        assert "latentDemand" in (truth/"truth.jsonl").read_text()
        assert json.loads((public/"manifest.json").read_bytes()) == result
        with pytest.raises(ValueError):
            export.generate(output=public)
        for name, info in result["tables"].items():
            assert hashlib.sha256((public/f"{name}.jsonl").read_bytes()).hexdigest() == info["contentSha256"]


def test_shards_partition_all_districts_once(verified, monkeypatch):
    monkeypatch.setattr(export, "validate_network", lambda: verified)
    first, second = [export.generate("coverage", days=1, shard_index=i, shard_count=2) for i in range(2)]
    assert not set(first["districtCodes"]) & set(second["districtCodes"])
    assert len(first["districtCodes"] + second["districtCodes"]) == verified["districts"]
    assert sum(x["tables"]["observations"]["rows"] for x in (first, second)) == verified["districts"]


def test_compact_facilities_include_operational_donors():
    sites = india.compact_facilities("369")
    assert [s["type"] for s in sites] == ["hospital", "hospital", "clinic"]
    assert [s["facilityId"] for s in sites[:2]] == ["FAC-369-001", "FAC-369-002"]
    members = {s["facilityId"] for s in sites} | {"STORE-369"}
    for site in sites:
        for sku in india.COMPACT_PRODUCTS:
            row = india.compact_position(site["facilityId"], sku)
            donors = {s["facilityId"] for s in row["sources"]}
            assert "STORE-369" in donors and len(donors) >= 2
            assert donors < members and row["facilityId"] not in donors
    with pytest.raises(ValueError):
        india.compact_position("FAC-369-003", "AMX500")
    with pytest.raises(ValueError):
        india.compact_position("FAC-369-001", "AZI500")


def test_compact_export_cache_matches_history(verified, monkeypatch):
    monkeypatch.setattr(export, "validate_network", lambda: verified)
    with TemporaryDirectory(dir=ROOT) as tmp:
        root = Path(tmp) / "compact"
        m = export.generate("compact", shard_count=verified["districts"], output=root)
        assert m["tables"]["observations"]["rows"] == 3 * 6 * 90
        assert m["tables"]["positions"]["rows"] == 18
        assert m["tables"]["store_positions"]["rows"] == 6
        key, expected = next(iter(m["historyFiles"].items()))
        compressed = (root/key).read_bytes()
        assert hashlib.sha256(compressed).hexdigest() == expected
        cache = json.loads(gzip.decompress(compressed))
        assert len(cache) == 18
        for key, observations in cache.items():
            fid, sku = key.split("|")
            assert observations == india.history(fid, sku, 90)
        assert "truth" not in m["tables"]


def test_batch_manifest_is_last_and_never_publishes_truth():
    class Recorder:
        def __init__(self):
            self.keys = []

        def put_object(self, **kwargs):
            self.keys.append(kwargs["Key"])
            assert kwargs["IfNoneMatch"] == "*"
            assert hashlib.sha256(kwargs["Body"].read()).hexdigest() == kwargs["Metadata"]["sha256"]

    with TemporaryDirectory(dir=ROOT) as tmp:
        root = Path(tmp)
        meta = {"datasetId": VERSION, "profile": "full", "shardIndex": 0, "shardCount": 790,
                "format": "parquet", "tables": {"observations": {}, "positions": {}, "facilities": {}}}
        (root/"manifest.json").write_text(json.dumps(meta))
        (root/"reference.json").write_text("{}")
        for name in [*meta["tables"], "truth"]:
            (root/f"{name}.parquet").write_bytes(b"stub")
        recorder = Recorder()
        uri = batch.publish(recorder, root, "example-output", "release-1", 0, 790)
        assert uri.endswith(recorder.keys[-1]) and uri.endswith("/manifest.json")
        assert not any("truth" in key for key in recorder.keys)
        with pytest.raises(ValueError):
            batch.publish(recorder, root, "example-output", "../", 0, 790)
