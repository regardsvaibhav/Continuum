"""A single supervisor delegates scoped investigations. All figures come from named tools."""

import re
from uuid import uuid4

from . import national as ops
from .agent_graph import SupplyGraph

_WORDS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
    "twenty",
]
_DAY = r"(?<![\d.])(-?\d+(?:\.\d+)?)\s*[- ]?\s*days?\b"
_NEXT = {
    "DRAFT": "The planner can submit it for independent review.",
    "IN_REVIEW": "An independent reviewer can approve or reject it.",
    "RESERVED": "Dispatch is pending.",
    "REQUISITIONED": "Check the linked purchase order.",
    "IN_TRANSIT": "The receiving team must verify the delivery.",
    "HELD": "Quality review is required before release or disposal.",
    "RECEIVED": "The receiving team recorded delivery.",
}


def scenario(question, current, prior):
    """Resolve explicit transit changes without interpreting a forecast horizon as a shipping delay."""
    ops.number(current, 0, 21)
    text = question.lower().replace("twenty-one", "21").replace("twenty one", "21")
    text = re.sub(r"\b(" + "|".join(_WORDS) + r")\b", lambda m: str(_WORDS.index(m[0])), text)
    previous = prior.get("delay", current)
    if re.search(r"\b(reset|original|current|selected|baseline) (scenario|delay|settings)\b", text):
        return current, previous
    if re.search(r"\b(no|without|remove the) (extra )?delay\b", text):
        return 0, previous
    match = re.search(r"\b(?:delay(?:ed)?|late|later)\s*(?:by|of|to|is|for|=)?\s*" + _DAY, text)
    match = match or re.search(
        _DAY + r"(?:[ -]+(?:supply|shipping|transit|delivery|shipment))?[ -]+(?:later?|delay\w*|longer)",
        text,
    )
    if (
        not match
        and (prior or "what if" in text)
        and not re.search(r"forecast|horizon|demand|history", text)
    ):
        match = re.search(_DAY, text)
    delay = previous
    if match:
        ops.require(match[1].isdigit(), "Use a whole number of extra transit days from 0 to 21.")
        delay = ops.number(int(match[1]), 0, 21)
    return delay, previous


class Mission:
    """A task receives only the pre-bound ontology graph. Only the supervisor commits the turn."""

    def __init__(self, graph, role, tasks):
        self.graph, self.role, self.tasks = graph, role, tasks
        self.trace, self.evidence, self.actions, self.lines = [], [], [], []
        self.run, self.forecast_id, self.decision = None, None, None
        self.pending = []

    def cite(self, kind, key, label, detail):
        self.evidence.append({"type": kind, "id": key, "label": label, "detail": detail})

    def view(self, name, label):
        self.actions.append({"kind": "view", "label": label, "view": name})

    def record(self, agent, title, tool, summary, output, status="complete"):
        self.trace.append(
            {
                "agent": agent,
                "title": title,
                "tool": tool,
                "status": status,
                "summary": summary,
                "output": {"links": self.graph.consume_paths(), **output},
            }
        )

    def disruptions(self, question):
        """Search the assigned disruption graph without changing the active facility."""
        incidents = []
        seen = set()
        for row, target, state in self.graph.disruptions(question):
            place = state if state.casefold() not in row["title"].casefold() else ""
            self.lines.append(" · ".join(x for x in (row["title"], place) if x))
            self.cite("Disruption", row["scenarioId"], row["title"], row["summary"])
            incidents.append({"id": row["scenarioId"], "status": row["status"], **target})
            if state not in seen:
                self.actions.append({"kind": "focus", "label": "Inspect " + state, **target})
                seen.add(state)
        if not incidents:
            self.lines.append("No matching disruptions are linked to your assigned area.")
        elif len(incidents) == 1:
            self.lines.append(self.evidence[0]["detail"])
        else:
            self.lines.insert(0, f"{len(incidents)} matching disruptions in the simulation.")
        self.record(
            "Ontology",
            "Locate disruption targets",
            "inspect_objects",
            f"{len(incidents)} disruptions · {len(seen)} linked destinations",
            {"disruptions": incidents},
        )

    def inspect(self):
        """Ontology specialist. Establish the evidence chain before running dependent tasks."""
        g = self.graph
        (pos,) = g.walk("Facility", "holds")
        (lot,) = g.walk("Position", "tracks")
        (product,) = g.walk("Batch", "identifies")
        available, reserve = pos["available"], pos["reserve"]
        self.lines.append(
            f"{pos['name']} · {g.sku}. {available:,} units available against a reserve of {reserve:,}."
        )
        self.cite("Facility", g.fid, pos["name"], f"District {pos['districtCode']} · {pos['asOf'][:10]}")
        self.cite(
            "Position",
            f"{g.fid}+{g.sku}+{lot['lotId']}",
            f"{available:,} available",
            f"Ledger revision {pos['version']}",
        )
        self.cite(
            "Batch",
            lot["lotId"],
            f"Expires {lot['expiry']}",
            f"{pos['held']:,} held · {pos['reserved']:,} reserved",
        )
        self.cite("Product", g.sku, product["label"], f"{product['storage'].capitalize()} storage")
        if "inventory" in self.tasks:
            self.lines.append(
                f"Of {pos['onHand']:,} on hand, {pos['held']:,} are held and {pos['reserved']:,} reserved."
            )
        if "links" in self.tasks:
            self.lines.append(
                f"This facility holds the position for batch {lot['lotId']}, linked to {product['label']}."
            )
        self.record(
            "Ontology",
            "Resolve linked objects",
            "inspect_objects",
            f"{product['label']} · {pos['name']}",
            {
                k: pos[k]
                for k in (
                    "facilityId",
                    "productId",
                    "lotId",
                    "asOf",
                    "onHand",
                    "available",
                    "reserve",
                    "held",
                    "reserved",
                    "onOrder",
                    "datasetId",
                    "version",
                )
            },
        )

    def logistics(self, compare_to):
        """Logistics specialist. Compare against the last scenario and rank eligible supply."""
        g = self.graph
        a = g.preview
        delay, before, after = a["params"]["delay"], a["before"], a["after"]
        data = {"delay": delay, "days": a["days"], "model": a["model"], "previewId": a["previewId"]}
        if compare_to != delay:
            baseline = g.compare(compare_to)
            data["comparison"] = {
                "delay": compare_to,
                "gap": baseline["before"]["reserveGap"],
                "unmet": baseline["before"]["unmet"],
            }
            self.lines.append(
                f"Changing the delay from {compare_to} to {delay} days takes the projected reserve gap "
                f"from {baseline['before']['reserveGap']:,} to {before['reserveGap']:,} units."
            )
        if "route" in self.tasks:
            legs = g.walk("Product", "resupplied via")
            route = g.route["current"]
            if route:
                names = [legs[0]["from"], *(leg["to"] for leg in legs)]
                self.lines.append(
                    f"Resupply takes {route['minutes']:,} minutes at up to {route['capacity']:,} units. "
                    + " → ".join(names)
                    + "."
                )
                data["route"] = {
                    "minutes": route["minutes"],
                    "capacity": route["capacity"],
                    "path": names,
                    "segments": [leg["segmentId"] for leg in legs],
                }
                lane = min(legs, key=lambda leg: leg["capacity"])
                self.cite(
                    "Lane",
                    lane["segmentId"],
                    f"{lane['from']} → {lane['to']}",
                    f"Capacity {lane['capacity']:,} units",
                )
            else:
                self.lines.append("No open supplier path reaches this site under the selected closures.")
                data["route"] = None
            self.view("Explorer", "Inspect route")
        sources = g.walk("Position", "can draw from")
        data["sources"] = [
            {k: x[k] for k in ("name", "segmentId", "reason", "free", "minutes", "proposed")}
            for x in sources
        ]
        units, purchase = sum(line["units"] for line in a["proposed"]), a["requisition"]
        self.decision = {
            "delay": delay,
            "days": a["days"],
            "unmet": before["unmet"],
            "afterUnmet": after["unmet"],
            "gap": before["reserveGap"],
            "afterGap": after["reserveGap"],
            "transferUnits": units,
            "requisition": purchase,
            "lines": a["proposed"],
        }
        data.update({k: v for k, v in self.decision.items() if k != "lines"})
        if "relief" in self.tasks or "inventory" in self.tasks or "route" in self.tasks:
            self.lines.append(
                f"Over {a['days']} days, {before['unmet']:,} units of demand would go unmet. "
                f"The gap including reserve is {before['reserveGap']:,}."
            )
        if "relief" in self.tasks or "route" in self.tasks:
            for line in a["proposed"]:
                self.lines.append(f"Move {line['units']:,} from {line['name']} ({line['lot']}).")
                self.cite(
                    "Batch",
                    line["lot"],
                    line["name"],
                    f"{line['units']:,} proposed · expires {line['expiry']}",
                )
            if purchase:
                self.lines.append(f"Request {purchase:,} more units through procurement.")
            if not units and before["reserveGap"]:
                self.lines.extend(
                    f"{s['name']} · {s['reason']}." for s in sources if s["reason"] != "Eligible"
                )
        self.record(
            "Logistics",
            "Compare supply options",
            "compare_supply",
            f"{len(sources)} sources checked · {units:,} units proposed",
            data,
        )

    def forecast(self, previous_id, request):
        """Forecast specialist. Reading run status is separate from explicit compute consent."""
        g = self.graph
        series = g.walk("Product", "issued as")
        notices = g.walk("Facility", "receives")
        observed = [x for x in series if not x["stockout"] and x["unitsIssued"] is not None]
        mean = sum(x["unitsIssued"] for x in observed) / len(observed) if observed else None
        detail = f"{len(observed)} of {len(series)} days observed"
        if mean is not None:
            detail += f" · {mean:,.1f} units per observed day"
        self.cite("Issue", series[-1]["eventId"], f"History through {series[-1]['date']}", detail)
        run, self.pending = g.forecast(previous_id, request)
        data = {
            "days": len(series),
            "observed": len(observed),
            "cutoff": series[-1]["date"],
            "eligibleNotices": [n["bulletinId"] for n in notices if n["eligibleForSteering"]],
        }
        status = "complete"
        if not run:
            self.lines.append(detail + ". No forecast is linked yet. Enable Run forecast to start one.")
        else:
            self.forecast_id = run["id"]
            if request is not None:
                self.run = run
            result = run.get("result", {})
            data.update({k: run[k] for k in ("id", "status", "horizon", "historyHash", "origin")})
            data["steering"] = result.get("steering")
            self.cite(
                "Forecast",
                run["id"],
                f"{run['horizon']}-day projection",
                f"{run['origin']} · {run['status']}",
            )
            if run.get("bulletinId"):
                self.cite("Advisory", run["bulletinId"], "Demand notice", run["context"][:180])
            if run["status"] == "queued":
                status = "queued"
                self.lines.append(
                    f"Chronos-3 forecast {run['id'][:8]} is queued for {run['horizon']} days. "
                    "The proposal still uses the selected scenario."
                )
            elif run["status"] == "failed":
                status = "review"
                self.lines.append("The forecast failed. Check Forecast lab before retrying.")
            else:
                values = result["baseline"]
                data["baseline"] = round(sum(x["p50"] for x in values), 1)
                self.lines.append(
                    f"{result['model']} projects {data['baseline']:,} units across {len(values)} days using daily medians."
                )
                if result.get("steered") and result.get("steering") == "applied":
                    status = "review"
                    data["steered"] = round(sum(x["p50"] for x in result["steered"]), 1)
                    self.lines.append(
                        f"Steered demand totals {data['steered']:,}. Review the translated assumptions before applying it."
                    )
                elif run["status"] == "control":
                    self.lines.append(
                        "This is the local control. Chronos-3 and steering require the AWS worker."
                    )
                elif run["context"]:
                    self.lines.append("No steering was applied.")
        self.view("Forecast lab", "Open forecast lab")
        self.record("Forecast", "Check demand evidence", "inspect_forecast", detail, data, status)

    def decide(self):
        """Decision specialist. Propose a revision-bound draft, never a transition or a reservation."""
        g, d = self.graph, self.decision
        changes = bool(d["transferUnits"] or d["requisition"])
        if d["transferUnits"]:
            title = "Transfer and procure" if d["requisition"] else "Transfer from linked stock"
            summary = (
                f"Transfers reduce projected unmet demand from {d['unmet']:,} to {d['afterUnmet']:,} units."
            )
        elif d["requisition"]:
            title, summary = (
                "Request replenishment",
                "Local transfers cannot cover this gap. Procurement lead time is unconfirmed.",
            )
        elif d["gap"]:
            title, summary = (
                "Monitor incoming stock",
                "Existing commitments cover the total quantity. Check arrival times for interim shortages.",
            )
        else:
            title, summary = "Maintain stock", "The selected scenario requires no additional movement."
        d.update(title=title, summary=summary)
        data = {"recommendation": title, "previewId": g.preview["previewId"]}
        if "updates" in self.tasks:
            plans = g.walk("Position", "evaluated in")
            orders = {o["sk"]: o["status"] for o in g.walk("Decision", "requests")}
            data["decisions"] = []
            if not plans:
                self.lines.append("No decisions are linked to this site and product yet.")
            for plan in plans:
                key, state = plan["id"], plan["status"]
                order = orders.get(key)
                detail = state.replace("_", " ").capitalize() + (
                    f" · order {order.lower()}" if order else ""
                )
                self.cite("Decision", key, f"Decision {key[:8]}", detail)
                data["decisions"].append(
                    {"id": key, "status": state, "version": plan["version"], "order": order}
                )
                self.lines.append(f"{key[:8]} · {detail}. " + _NEXT.get(state, "No open transfer action."))
            self.view("Decisions", "Review decisions")
        stage = changes and self.role == "planner" and "relief" in self.tasks
        if "relief" in self.tasks:
            if stage:
                self.actions.insert(
                    0,
                    {
                        "kind": "draft",
                        "label": "Create draft",
                        "requiresApproval": True,
                        "body": {**g.preview["params"], "previewId": g.preview["previewId"]},
                    },
                )
            elif changes:
                self.lines.append("Only a planner can create a draft.")
        if "links" in self.tasks:
            self.view("Ontology", "Explore ontology")
        self.view("Network", "Open network")
        self.record(
            "Decisions",
            "Recommend next steps",
            "review_decisions",
            title,
            data,
            "review" if stage else "complete",
        )

    def finish(self, model, thread, turn):
        return {
            "threadId": thread,
            "turn": turn,
            "model": model,
            "run": self.run,
            "answer": "\n".join(line.strip() for line in self.lines),
            "plan": [{k: t[k] for k in ("agent", "title", "status")} for t in self.trace],
            "trace": self.trace,
            "evidence": self.evidence[:10],
            "actions": self.actions[:3],
            "decision": self.decision,
        }


def supervise(repo, person, body, choose, budget):
    question = body["question"].strip()
    ops.require(0 < len(question) <= 1000, "Supply a question up to 1,000 characters.")
    steer = body.get("steer", False)
    ops.require(type(steer) is bool, "Choose whether to run a forecast.")
    request = None
    if steer:
        ops.permit(person, "planner", "analyst")
        note = body.get("note", question)
        ops.require(isinstance(note, str) and len(note) <= 1000, "Supply a note up to 1,000 characters.")
        request = {
            "note": note,
            "bulletinId": body.get("bulletinId"),
            "horizon": ops.number(body.get("horizon", 28), 7, 56),
        }
    graph = SupplyGraph(repo, person, body)
    prior = {}
    thread = body.get("threadId")
    pk = "THREAD#" + person["id"]
    if thread:
        ops.require(re.fullmatch("[0-9a-f]{32}", thread), "Invalid conversation identifier.")
        prior = repo.get(pk, thread)
        ops.require(
            prior and prior["facilityId"] == graph.fid and prior["productId"] == graph.sku,
            "Start a conversation for this site and product.",
            403,
        )
        ops.require(prior["turn"] < 8, "Start a new conversation after eight turns.", 409)
    else:
        thread = uuid4().hex
    turn = prior.get("turn", 0) + 1
    delay, previous = scenario(question, body.get("delay", 0), prior)
    graph.params["delay"] = delay
    context = {
        "facility": graph.site["name"],
        "product": graph.sku,
        "delayDays": delay,
        "previousTasks": prior.get("tasks", []),
        "previousDelayDays": previous,
    }
    tasks, model = choose(question, context)
    if steer and "forecast" not in tasks:
        tasks.append("forecast")
    if delay != previous and "relief" not in tasks:
        tasks.append("relief")
    discovery = "disruptions" in tasks or re.search(
        r"\b(disruptions|incidents|bridge closure)\b", question, re.IGNORECASE
    )
    if discovery and not steer:
        tasks = ["disruptions"]
    mission = Mission(graph, person["role"], tasks)
    if tasks == ["disruptions"]:
        mission.disruptions(question)
        object_id = graph.fid
    else:
        mission.inspect()
        mission.logistics(previous)
        if "forecast" in tasks:
            if steer:
                budget(repo, person, "forecast", 12)
            mission.forecast(prior.get("forecastId") or graph.params.get("forecastId"), request)
        mission.decide()
        object_id = graph.preview["previewId"]
    state = {
        "turn": turn,
        "facilityId": graph.fid,
        "productId": graph.sku,
        "tasks": tasks,
        "delay": delay,
        "forecastId": mission.forecast_id or prior.get("forecastId"),
    }
    write = (
        {"update": (pk, thread), "expect": {"turn": turn - 1}, "set": state}
        if prior
        else {"put": {"pk": pk, "sk": thread, **state}, "ifNotExists": True}
    )
    audit = ops.event(
        person,
        graph.site,
        "PLANNER",
        object_id,
        model=model,
        turn=turn,
        tasks=tasks,
        tools=[step["tool"] for step in mission.trace],
    )
    repo.transact([write, audit, *mission.pending])
    return mission.finish(model, thread, turn)
