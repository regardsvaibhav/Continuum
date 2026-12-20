"""Scope-bound ontology adapter. Specialists receive object links, never a database query tool."""

import re

from . import compact, ontology, synthetic
from . import national as ops
from .reference import canonical_hash


def _target(target, districts):
    if target.startswith("FAC-"):
        site = compact.facility(target)
        return {k: site[k] for k in ("stateCode", "districtCode", "facilityId")}
    if target.startswith("STORE-"):
        district = districts[target.removeprefix("STORE-")]
        return {k: district[k] for k in ("stateCode", "districtCode")}
    if target.startswith("HUB-"):
        return {"stateCode": target.removeprefix("HUB-")}
    return None


def visible_disruptions(person, selected=None):
    """Hide any unassigned or non-geographic targets before ranking a user's search."""
    states, districts, _ = synthetic.directory()
    allowed = set(states if selected is None else selected)
    if person.get("stateCode"):
        allowed &= {person["stateCode"]}
    district = person.get("districtCode")
    if district:
        allowed &= {districts[district]["stateCode"]}
    rows = []
    for incident in synthetic.scenarios():
        codes = [s for s in incident["stateCodes"] if s in allowed]
        if not codes:
            continue
        targets = []
        for key in incident["targetIds"]:
            target = _target(key, districts)
            if (
                target
                and target["stateCode"] in codes
                and (not district or target.get("districtCode") == district)
            ):
                targets.append(key)
        if targets:
            filtered = {**incident, "stateCodes": codes, "targetIds": targets}
            if district or person.get("stateCode"):
                filtered.pop("ownerId", None)
                if len(codes) < len(incident["stateCodes"]) or district:
                    filtered["summary"] = (
                        f"{incident['title']} affects {len(targets)} linked objects in your area."
                    )
            rows.append(filtered)
    return rows


class SupplyGraph:
    """Resolve only implemented, registered links reachable from the selected site.

    A path carries its source type and all resolved rows. The target and relation come
    from the ontology, not from the model. The facility and product cannot be replaced.
    """

    def __init__(self, repo, person, body):
        self._repo = repo
        self._person = person
        self.site = compact.facility(body["facilityId"])
        ops.check_scope(person, self.site)
        self.fid, self.sku = self.site["facilityId"], body["productId"]
        ops.require(
            isinstance(self.sku, str) and self.sku in synthetic.COMPACT_PRODUCTS, "Unknown product."
        )
        self.params = {
            key: body[key]
            for key in (
                "facilityId",
                "productId",
                "delay",
                "dailyUse",
                "closed",
                "forecastId",
                "branch",
                "reviewed",
            )
            if key in body
        }
        self._links = {(s, relation): t for s, relation, t, _ in ontology.EDGES}
        self._scope = {"Facility": [self.site]}
        self._paths = []

    def walk(self, source, relation):
        """Only expand previously resolved nodes. Reject a removed or remapped link."""
        target = self._links.get((source, relation))
        resolvers = {
            ("Facility", "holds", "Position"): self._positions,
            ("Facility", "receives", "Advisory"): lambda site: compact.advisories(site["facilityId"]),
            ("Position", "tracks", "Batch"): lambda p: [
                {k: p[k] for k in ("lotId", "productId", "expiry")}
            ],
            ("Batch", "identifies", "Product"): lambda lot: [
                p for p in compact.products(self.fid) if p["productId"] == lot["productId"]
            ],
            ("Position", "can draw from", "Position"): self._donors,
            ("Position", "evaluated in", "Decision"): self._decisions,
            ("Product", "issued as", "Issue"): lambda item: compact.history(self.fid, item["productId"]),
            ("Product", "resupplied via", "Lane"): self._lanes,
            ("Decision", "requests", "Requisition"): self._orders,
        }
        resolve = resolvers.get((source, relation, target))
        ops.require(resolve and source in self._scope, "The requested ontology link is unavailable.", 409)
        rows = [target_row for row in self._scope[source] for target_row in resolve(row)]
        # Donors are a terminal expansion. Never replace the root position with another facility's inventory.
        if source != target:
            self._scope[target] = rows
        self._record(source, relation, target, len(rows))
        return rows

    def _record(self, source, relation, target, count):
        self._paths.append({"source": source, "relation": relation, "target": target, "count": count})

    def consume_paths(self):
        paths, self._paths = self._paths, []
        return paths

    def disruptions(self, question):
        states, districts, _ = synthetic.directory()
        q = question.casefold()
        selected = {s for s, state in states.items() if state["name"].casefold() in q}
        rows = visible_disruptions(self._person, selected or None)
        ops.require(
            self._links.get(("Jurisdiction", "affected by")) == "Disruption",
            "Missing disruption relationship.",
            409,
        )
        self._record("Jurisdiction", "affected by", "Disruption", len(rows))
        terms = set(re.findall("[a-z]{4,}", q)) - {
            "where",
            "across",
            "india",
            "network",
            "affect",
            "current",
            "supply",
        }

        def score(row):
            text = (row["title"] + " " + row["scenarioId"]).casefold()
            return len(terms.intersection(re.findall("[a-z]{4,}", text)))

        ranked = sorted(rows, key=score, reverse=True)
        if ranked and score(ranked[0]):
            ranked = [r for r in ranked if score(r)]
        for row in ranked[:7]:
            targets = [_target(k, districts) for k in row["targetIds"]]
            target = max(targets, key=len)  # Most specific linked location, usually a facility.
            ops.check_scope(self._person, target)
            relation, kind = {
                3: ("affects facility", "Facility"),
                2: ("affects store", "Store"),
                1: ("affects hub in", "Jurisdiction"),
            }[len(target)]
            ops.require(
                self._links.get(("Disruption", relation)) == kind, "Missing disruption target link.", 409
            )
            self._record("Disruption", relation, kind, 1)
            yield row, target, states[target["stateCode"]]["name"]

    def _positions(self, site):
        self.preview = ops.evaluate(self._repo, self._person, self.params)
        self._check_pair(self.preview["position"])
        return [self.preview["position"]]

    def _donors(self, position):
        candidates = self.preview["candidates"]
        for row in candidates:
            ops.check_scope(self._person, row)
            ops.require(row["districtCode"] == position["districtCode"], "Unlinked source.", 409)
        return candidates

    def _lanes(self, product):
        self.route = compact.routes(self.fid, product["productId"], self.params.get("closed", []))
        return (self.route["current"] or {}).get("legs", [])

    def _decisions(self, position):
        key = "DECISIONS#" + position["facilityId"] + "#" + position["productId"]
        for link in self._repo.query(key, newest_first=True, limit=3):
            decision = self._repo.get("DECISION", link["id"])
            ops.require(decision, "Broken decision link.", 409)
            ops.check_scope(self._person, decision)
            self._check_pair(decision["preview"]["position"])
            yield decision

    def _orders(self, decision):
        if decision["preview"]["requisition"]:
            order = self._repo.get("ORDER", decision["id"])
            if order:
                self._check_pair(order)
                yield order

    def _check_pair(self, row):
        ops.check_scope(self._person, row)
        ops.require(row["facilityId"] == self.fid and row["productId"] == self.sku, "Object mismatch.", 409)

    def compare(self, delay):
        """An alternative activation of the same Facility → Position link."""
        ops.require("Position" in self._scope, "Inspect the position first.", 409)
        other = ops.evaluate(self._repo, self._person, {**self.params, "delay": delay})

        def versions(a):
            return {s["facilityId"]: s["version"] for s in (a["position"], *a["candidates"])}

        ops.require(
            versions(other) == versions(self.preview),
            "Inventory changed while comparing scenarios. Refresh and retry.",
            409,
        )
        self._record("Facility", "holds", "Position", 1)
        return other

    def forecast(self, prior_id, request=None):
        """Traverse only a forecast backed by this release and its exact Issue series."""
        series = self._scope.get("Issue")
        ops.require(
            series and self._links.get(("Issue", "feeds")) == "Forecast", "Missing forecast link.", 409
        )
        writes = []
        if request is not None:
            run, writes = ops.prepare_forecast(
                self._person, {**request, "facilityId": self.fid, "productId": self.sku}
            )
        else:
            if not prior_id:
                index = self._repo.query("RUNS#" + self.fid + "#" + self.sku, newest_first=True, limit=1)
                prior_id = index[0]["id"] if index else None
            if not prior_id:
                self._record("Issue", "feeds", "Forecast", 0)
                return None, writes
            run = ops.run_record(self._repo, self._person, prior_id)
        self._check_pair(run)
        ops.require(
            run["datasetId"] == compact.VERSION and run["historyHash"] == canonical_hash(series),
            "Forecast history does not match the selected issue series.",
            409,
        )
        self._record("Issue", "feeds", "Forecast", 1)
        if run.get("bulletinId"):
            linked = any(a["bulletinId"] == run["bulletinId"] for a in self._scope.get("Advisory", []))
            ops.require(
                linked and self._links.get(("Advisory", "steers")) == "Forecast",
                "Missing notice link.",
                409,
            )
            self._record("Advisory", "steers", "Forecast", 1)
        return run, writes
