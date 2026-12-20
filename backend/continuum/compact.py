"""The pilot serves only the small, pinned 90-day release. AWS reads the published data."""

import gzip
import hashlib
import heapq
import json
import os
from functools import lru_cache
from itertools import count
from datetime import timedelta

from . import synthetic as net
from .synthetic.network import local_lanes
from .service import ApiError

PREFIX = "synthetic/" + net.VERSION + "/compact-v1/"
VERSION = net.VERSION + "-compact-v1"
MANIFEST_SHA256 = "9def89d0c8db3026fd2983bc532408261b44d43e77806c48fee44d87ab9ba788"


def overview():
    data = net.overview()
    for state in data["states"]:
        state["facilities"] = state["districts"] * 3
    counts = data["counts"]
    counts.update(
        facilities=counts["districts"] * 3,
        products=6,
        activeSeries=counts["districts"] * 18,
        historyDays=90,
        dailyObservations=counts["districts"] * 18 * 90,
    )
    counts.pop("lanes")
    data.update(
        datasetId=VERSION,
        historyStart=(net.START + timedelta(days=net.DAYS - 90)).isoformat(),
        historyMode="versioned-s3" if os.getenv("RUN_BUCKET") else "local-replay",
    )
    return data


def districts(state):
    return [{**d, "facilities": 3, "tiers": {"hospital": 2, "clinic": 1}} for d in net.districts(state)]


def facility(fid):
    site = net.facility(fid)
    if fid not in {s["facilityId"] for s in net.compact_facilities(site["districtCode"])}:
        raise ValueError("Outside compact release")
    return site


def products(fid):
    facility(fid)
    return [x for x in net.products(fid) if x["productId"] in net.COMPACT_PRODUCTS]


def position(fid, sku):
    p = net.compact_position(fid, sku)
    p["datasetId"] = VERSION
    return p


def advisories(fid):
    site = facility(fid)
    return [
        x
        for scenario in net.scenarios()
        for x in net.bulletins(scenario["scenarioId"])
        if x["targetId"] in (fid, site["storeId"], "HUB-" + site["stateCode"])
    ]


@lru_cache(maxsize=1)
def backbone():
    edges = []
    for link in net.lanes():
        if link["to"].startswith("STORE-"):
            break
        edges.append(link)
    return edges


def routes(fid, sku, closed=()):
    """Shortest directed path for resupply. Local relief donors use a separate ledger."""
    from .synthetic.network import _lane

    site = facility(fid)
    item = next((x for x in products(fid) if x["productId"] == sku), None)
    if not item:
        raise ValueError("Unknown product")
    store = site["storeId"]
    hub = "HUB-" + site["stateCode"]
    start = item["supplierId"]
    edges = [*backbone(), _lane(hub, store, "road", 360, 60000), *local_lanes(site)]
    relevant = [e for e in edges if e["from"] in (start, hub, store) or e["from"].startswith("DEPOT-")]
    if (
        not isinstance(closed, (list, tuple))
        or len(closed) > 12
        or not set(closed) <= {e["segmentId"] for e in relevant}
    ):
        raise ValueError("Unknown upstream closure")

    def route(blocked):
        seq = count()
        queue = [(0, next(seq), start, [])]
        visited = set()
        while queue:
            minutes, _, node, legs = heapq.heappop(queue)
            if node in visited:
                continue
            visited.add(node)
            if node == fid:
                return {"minutes": minutes, "capacity": min(e["capacity"] for e in legs), "legs": legs}
            for edge in relevant:
                if edge["from"] != node or edge["segmentId"] in blocked:
                    continue
                if item["storage"] == "cold" and not edge["coldCapable"]:
                    continue
                if edge["to"] != fid and edge["to"].startswith("HUB-") and edge["to"] != hub:
                    continue
                wait = 0
                if len(edge["serviceDays"]) < 7:
                    from datetime import datetime

                    arrival = datetime.fromisoformat(net.AS_OF) + timedelta(minutes=minutes)
                    wait = next(
                        i * 1440
                        for i in range(7)
                        if (arrival + timedelta(days=i)).isoweekday() in edge["serviceDays"]
                    )
                heapq.heappush(
                    queue,
                    (
                        minutes + edge["minutes"] + wait,
                        next(seq),
                        edge["to"],
                        legs + [{**edge, "wait": wait}],
                    ),
                )
        return None

    normal = route([])
    return {
        "supplier": start,
        "storage": item["storage"],
        "normal": normal,
        "current": route(closed) if closed else normal,
        "closed": list(closed),
    }


@lru_cache(maxsize=1)
def manifest(bucket):
    import boto3

    data = boto3.client("s3").get_object(Bucket=bucket, Key=PREFIX + "manifest.json")["Body"].read()
    if hashlib.sha256(data).hexdigest() != MANIFEST_SHA256:
        raise ApiError(503, "data_integrity", "Unexpected snapshot manifest")
    return json.loads(data)


@lru_cache(maxsize=8)
def cache(bucket, district):
    import boto3

    path = f"history/{district}.json.gz"
    data = boto3.client("s3").get_object(Bucket=bucket, Key=PREFIX + path)["Body"].read()
    if hashlib.sha256(data).hexdigest() != manifest(bucket)["historyFiles"][path]:
        raise ApiError(503, "data_integrity", "Snapshot integrity check failed")
    return json.loads(gzip.decompress(data))


def history(fid, sku, days=90):
    site = facility(fid)
    if sku not in net.COMPACT_PRODUCTS or not 1 <= days <= 90:
        raise ValueError("Outside compact release")
    bucket = os.getenv("RUN_BUCKET")
    if not bucket:
        return net.history(fid, sku, days)
    return cache(bucket, site["districtCode"])[fid + "|" + sku][-days:]
