"""The same object, link and action descriptors drive discovery, policy and the editor."""

import re
from .national import require, permit, event, check_scope
from .workflow import now_iso

# type, identity, interface, title property, properties
TYPES = [
    ("Jurisdiction", "stateCode", "Place", "name", "region hubId facilities districts"),
    ("District", "districtCode", "Place", "name", "stateCode storeId facilities profile"),
    ("Facility", "facilityId", "StockHolder", "name", "type districtCode stateCode lat lon profile ownerId"),
    ("Store", "facilityId", "StockHolder", "name", "districtCode stateCode lat lon"),
    ("Product", "productId", "CatalogItem", "label", "name unit storage supplierId unitsPerPack unitCostInr"),
    ("Batch", "lotId", "Traceable", "lotId", "productId expiry"),
    (
        "Position",
        "facilityId+productId+lotId",
        "Traceable",
        "facilityId",
        "onHand held available reserved incoming onOrder reserve version",
    ),
    ("Lane", "segmentId", "CapacityConstrained", "segmentId", "from to mode capacity minutes"),
    (
        "Issue",
        "eventId",
        "Observation",
        "date",
        "facilityId productId unitsIssued stockout quality reportedAt ingestedAt",
    ),
    ("Forecast", "id", "EvidenceBacked", "context", "cutoff historyHash datasetId horizon result status"),
    ("Shipment", "shipmentId", "Traceable", "shipmentId", "from to units status"),
    ("Decision", "id", "Reviewable", "id", "owner version preview status createdAt"),
    ("Requisition", "sk", "Reviewable", "sk", "facilityId productId units status"),
    ("Discrepancy", "sk", "Reviewable", "sk", "missing status"),
    ("Advisory", "bulletinId", "EvidenceBacked", "text", "publishedAt ingestedAt"),
    ("Disruption", "scenarioId", "EvidenceBacked", "title", "status stateCodes targetIds summary"),
    ("Event", "sk", "EvidenceBacked", "action", "actor role at objectId detail"),
]
EDGES = [
    ("Jurisdiction", "contains", "District", "1:N"),
    ("Jurisdiction", "affected by", "Disruption", "N:M"),
    ("Disruption", "affects facility", "Facility", "N:M"),
    ("Disruption", "affects store", "Store", "N:M"),
    ("Disruption", "affects hub in", "Jurisdiction", "N:M"),
    ("District", "supports", "Facility", "1:N"),
    ("District", "operates", "Store", "1:N"),
    ("Facility", "holds", "Position", "1:N"),
    ("Facility", "receives", "Advisory", "N:M"),
    ("Store", "holds", "Position", "1:N"),
    ("Position", "tracks", "Batch", "N:1"),
    ("Position", "can draw from", "Position", "N:M"),
    ("Position", "evaluated in", "Decision", "1:N"),
    ("Batch", "identifies", "Product", "N:1"),
    ("Product", "issued as", "Issue", "1:N"),
    ("Product", "resupplied via", "Lane", "N:M"),
    ("Issue", "feeds", "Forecast", "N:M"),
    ("Advisory", "steers", "Forecast", "N:M"),
    ("Forecast", "informs", "Decision", "1:N"),
    ("Decision", "reserves", "Position", "N:M"),
    ("Decision", "requests", "Requisition", "1:1"),
    ("Decision", "initiates", "Shipment", "1:N"),
    ("Shipment", "traverses", "Lane", "N:M"),
    ("Shipment", "carries", "Batch", "N:M"),
    ("Shipment", "reports", "Discrepancy", "1:N"),
    ("Decision", "records", "Event", "1:N"),
]
ACTIONS = {
    "planner": ["create", "submit", "cancel", "forecast", "compare"],
    "reviewer": ["approve", "reject", "publish"],
    "dispatcher": ["dispatch"],
    "receiver": ["receive", "accept"],
    "quality": ["release", "dispose", "recall"],
    "procurement": ["acknowledge", "ship"],
    "steward": ["schema", "rule", "module", "pipeline", "logic"],
    "analyst": ["compare"],
}


def registry(repo):
    types = [
        {
            "name": n,
            "key": k,
            "interface": i,
            "title": t,
            "fields": list(dict.fromkeys(k.split("+") + [t] + fields.split())),
        }
        for n, k, i, t, fields in TYPES
    ]
    edges = [dict(source=a, relation=r, target=b, cardinality=c) for a, r, b, c in EDGES]
    assets = [a for a in repo.query("ARTIFACT") if a["status"] == "PUBLISHED"]
    for a in assets:
        if a["kind"] == "schema":
            types.append(a["spec"])
            edges.append(a["spec"]["link"])
    return {"types": types, "links": edges, "actions": ACTIONS, "assets": assets}


def define(repo, person, body):
    permit(person, "steward")
    require(
        not person.get("stateCode") and not person.get("districtCode"), "National builder role required", 403
    )
    name, kind, spec = body["name"], body["kind"], body["spec"]
    require(re.fullmatch("[A-Za-z][A-Za-z0-9_]{2,50}", name), "Use a unique API name")
    require(kind in ACTIONS["steward"] and isinstance(spec, dict), "Unknown configuration")
    if kind == "schema":
        base = {n: set(k.split("+") + [t] + fields.split()) for n, k, i, t, fields in TYPES}
        src = spec["source"]
        require(
            name not in base
            and src in base
            and spec["target"] in base
            and spec["key"] in base[src]
            and spec["title"] in base[src]
            and 0 < len(spec["fields"]) <= 30
            and set(spec["fields"]).issubset(base[src]),
            "Map each property to its source first.",
        )
        require(
            spec["relation"].strip() and spec["cardinality"] in ("1:1", "1:N", "N:1", "N:M"),
            "Supply a link and cardinality.",
        )
        spec = {
            "name": name,
            "interface": "EvidenceBacked",
            "source": src,
            "key": spec["key"],
            "title": spec["title"],
            "fields": list(dict.fromkeys([spec["key"], spec["title"], *spec["fields"]])),
            "link": {
                "source": name,
                "target": spec["target"],
                "cardinality": spec["cardinality"],
                "relation": spec["relation"],
            },
        }
    if kind == "rule":
        require(
            spec["metric"] in ("unmet", "reserveGap")
            and type(spec["threshold"]) == int
            and spec["threshold"] >= 0,
            "Select a metric and threshold",
        )
    if kind == "module":
        require(
            bool(spec["widgets"])
            and set(spec["widgets"]) <= {"Projection", "Stock", "Sources", "Evidence", "Map"},
            "Choose supported widgets.",
        )
    if kind == "pipeline":
        require(
            spec["steps"] and set(spec["steps"]) <= {"observed", "removeZeros", "lastWeek"},
            "Choose supported transforms.",
        )
    if kind == "logic":
        require(
            spec["steps"] and set(spec["steps"]) <= {"position", "projection", "candidates", "requisition"},
            "Choose approved read-only steps.",
        )
    current = repo.get("ARTIFACT", name)
    require(not current or current["kind"] == kind, "Artifact kind cannot change", 409)
    version = current["version"] + 1 if current else 1
    row = {
        "pk": "BRANCH",
        "sk": name + "#" + str(version),
        "name": name,
        "kind": kind,
        "version": version,
        "status": "DRAFT",
        "spec": spec,
        "author": person["id"],
        "createdAt": now_iso(),
    }
    repo.transact([{"put": row, "ifNotExists": True}, event(person, {}, "BRANCH", row["sk"])])
    return row


def publish(repo, person, body):
    permit(person, "reviewer")
    require(not person.get("stateCode") and not person.get("districtCode"), "National review required", 403)
    row = repo.get("BRANCH", body["key"])
    require(
        row and row["status"] == "DRAFT" and row["author"] != person["id"], "Independent review required", 403
    )
    asset = {**row, "status": "PUBLISHED", "reviewer": person["id"], "publishedAt": now_iso()}
    op = (
        {"put": {**asset, "pk": "ARTIFACT", "sk": row["name"]}, "ifNotExists": True}
        if row["version"] == 1
        else {
            "update": ("ARTIFACT", row["name"]),
            "expect": {"version": row["version"] - 1},
            "set": {k: v for k, v in asset.items() if k not in ("pk", "sk")},
        }
    )
    repo.transact(
        [
            op,
            {
                "update": ("BRANCH", row["sk"]),
                "expect": {"status": "DRAFT"},
                "set": {"status": "PUBLISHED", "reviewer": person["id"]},
            },
            event(person, {}, "PUBLISH", row["sk"]),
        ]
    )
    return asset


def execute(repo, person, preview, history):
    p = preview["position"]
    check_scope(person, p)
    alerts, modules, projections, analyses = [], [], {}, {}
    for asset in registry(repo)["assets"]:
        name, kind, spec = asset["name"], asset["kind"], asset["spec"]
        if kind == "rule":
            value = preview["before"][spec["metric"]]
            if value > spec["threshold"]:
                alerts.append({"name": name, "metric": spec["metric"], "value": value})
        elif kind == "module":
            modules.append({"name": name, "widgets": spec["widgets"]})
        elif kind == "logic":
            analyses[name] = {k: preview["before" if k == "projection" else k] for k in spec["steps"]}
        elif kind == "pipeline":
            rows = history
            for step in spec["steps"]:
                if step == "observed":
                    rows = [x for x in rows if x["quality"] in ("zero", "observed")]
                if step == "removeZeros":
                    rows = [x for x in rows if x["unitsIssued"]]
                if step == "lastWeek":
                    rows = rows[-7:]
            analyses[name] = {"count": len(rows), "units": sum(x["unitsIssued"] or 0 for x in rows)}
        elif kind == "schema":
            rows = {
                "Position": [p],
                "Batch": [p],
                "Facility": [p],
                "Issue": history,
                "Lane": [
                    {**s, "from": s["facilityId"], "to": p["facilityId"]} for s in preview["candidates"]
                ],
            }
            projections[name] = [{k: r.get(k) for k in spec["fields"]} for r in rows.get(spec["source"], [])]
    return {"alerts": alerts, "modules": modules, "objects": projections, "analyses": analyses}
