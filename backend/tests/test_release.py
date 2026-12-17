"""Release tests from the design specification (page 12)."""
import pytest

from continuum import engine, service, workflow
from continuum.ingest import ingest
from continuum.reference import get_reference
from continuum.repo import LocalRepo
from continuum.service import ApiError

OFFICER = "officer.anantnag"


@pytest.fixture()
def repo():
    r = LocalRepo()
    workflow.reset(r)
    return r


# ---------------------------------------------------------------- engine
def test_spec_table_usual_and_winter():
    usual = engine.project_stock(5000, 500, 1000, 3, 4000)
    assert usual["demandBeforeDelivery"] == 1500
    assert usual["coverDays"] == 10
    assert usual["demandPlusReserve"] == 2500
    assert usual["reserveGap"] == 0
    winter = engine.project_stock(5000, 800, 1000, 7, 4000)
    assert winter["demandBeforeDelivery"] == 5600
    assert winter["coverDays"] == 6.25
    assert winter["demandPlusReserve"] == 6600
    assert winter["reserveGap"] == 1600
    assert winter["demandGap"] == 600
    assert winter["unmetUnits"] == 600
    assert winter["hoursShortBeforeDelivery"] == 18
    assert winter["firstBelowReserveDays"] == 5


def test_staggered_receipt_cannot_cover_earlier_shortage():
    # 3,000 units at 800/day runs out at 3.75 days; a day-seven receipt doesn't help day four.
    p = engine.project_stock(3000, 800, 0, 10, 0, receipts=[(7, 10000, "late")])
    assert p["firstShortfallDays"] == 3.75
    assert p["demandGap"] == 2600  # checked just before the day-seven receipt
    assert p["unmetUnits"] == 2600


# ---------------------------------------------------------------- service (spec scenarios)
def test_baseline_no_transfers(repo):
    plan = service.plan_transfers(repo, service.normalize_scenario("baseline"), "ANT-A", "AMX500")
    assert plan["before"]["usable"] == 5000
    assert plan["forecast"]["dailyUse"] == 500
    assert plan["before"]["deliveryDays"] == 3
    assert plan["needUnits"] == 0
    assert plan["proposed"] == []
    assert plan["requisition"] is None


def test_snowstorm_transfers(repo):
    plan = service.plan_transfers(repo, service.normalize_scenario("snow-07"), "ANT-A", "AMX500")
    assert plan["demandGapUnits"] == 600 and plan["needUnits"] == 1600
    by_src = {}
    for l in plan["proposed"]:
        by_src[l["from"]] = by_src.get(l["from"], 0) + l["units"]
    assert by_src == {"ANT-B": 1200, "ANT-C": 400}
    assert plan["projectedEndUnits"] == 1000
    assert plan["reserveGapUnits"] == 0 and plan["requisition"] is None
    surplus = {c["from"]: c["surplus"] for c in plan["candidates"]}
    assert surplus == {"ANT-B": 1200, "ANT-C": 3000}
    reasons = {e["from"]: e["reason"] for e in plan["excluded"]}
    assert reasons["WH-JMU"] == "scheduled_delivery"
    assert reasons["WH-ANT"] in ("lot_on_hold", "no_surplus")
    assert reasons["WH-SGR"] == "no_surplus"


def test_closed_local_road(repo):
    plan = service.plan_transfers(repo, service.normalize_scenario("snow-07-C-closed"), "ANT-A", "AMX500")
    assert [(l["from"], l["lot"], l["units"]) for l in plan["proposed"]] == [("ANT-B", "L17", 1200)]
    assert plan["unmetDemandUnits"] == 0
    assert plan["reserveGapUnits"] == 400
    assert plan["projectedEndUnits"] == 600
    assert {"from": "ANT-C", "reason": "route_closed"}.items() <= next(
        e for e in plan["excluded"] if e["from"] == "ANT-C").items()
    assert plan["requisition"]["units"] == 400 and plan["requisition"]["afterReserveDeadline"]


def test_bad_data():
    ref = get_reference()
    res = ingest(ref.reports, ref.catalogue, ref.fac)
    b = next(p for p in res["positions"] if p["facilityId"] == "ANT-B" and p["productId"] == "AMX500")
    assert b["onHand"] == 2400 and b["reserved"] == 200  # duplicate E-1001 ignored
    assert [d["eventId"] for d in res["duplicates"]] == ["E-1001"]
    q = next(q for q in res["quarantine"] if q["eventId"] == "E-1002")
    assert "missing_pack_conversion" in q["reasons"]
    th = service.thermal()
    assert th["options"]["wait"]["firstExcursionHours"] is not None
    assert th["options"]["divert"]["withinLimits"]


# ---------------------------------------------------------------- workflow
def _approve_flow(repo, scenario="snow-07-C-closed", request_id="req-1"):
    orch = workflow.LocalOrchestrator()
    plan = workflow.create_plan(repo, scenario, "ANT-A", "AMX500", OFFICER)
    apv = workflow.submit_for_review(repo, orch, plan["planId"], plan["revision"], plan["planHash"], OFFICER)
    return orch, plan, apv, workflow.decide(repo, orch, apv["approvalId"], "approve", OFFICER, request_id)


def test_access_violation(repo):
    with pytest.raises(ApiError) as e:
        workflow.create_plan(repo, "snow-07", "ANT-A", "AMX500", "officer.baramulla")
    assert e.value.code == "forbidden_district"
    orch, plan, apv, _ = _approve_flow(repo)
    from handlers.agent_tools import TOOL_NAMES
    assert not {"submit_for_review", "decide", "reserve_transfer", "approve"} & set(TOOL_NAMES)


def test_reserve_and_replay(repo):
    orch, plan, apv, res = _approve_flow(repo)
    assert res["approval"]["state"] == "RESERVED" and len(res["transfers"]) == 1
    lot = repo.get("FAC#ANT-B", "POS#AMX500#L17")
    assert lot["reserved"] == 1400 and lot["available"] == 1000
    again = workflow.decide(repo, orch, apv["approvalId"], "approve", OFFICER, "req-1")
    assert again["replayed"] and again["approval"]["transferIds"] == res["approval"]["transferIds"]
    assert repo.get("FAC#ANT-B", "POS#AMX500#L17")["reserved"] == 1400  # unchanged


def test_conflicting_plan_rejected(repo):
    orch = workflow.LocalOrchestrator()
    p1 = workflow.create_plan(repo, "snow-07-C-closed", "ANT-A", "AMX500", OFFICER)
    p2 = workflow.create_plan(repo, "snow-07-C-closed", "ANT-A", "AMX500", OFFICER)
    a1 = workflow.submit_for_review(repo, orch, p1["planId"], 1, p1["planHash"], OFFICER)
    a2 = workflow.submit_for_review(repo, orch, p2["planId"], 1, p2["planHash"], OFFICER)
    assert workflow.decide(repo, orch, a1["approvalId"], "approve", OFFICER, "r1")["approval"]["state"] == "RESERVED"
    r2 = workflow.decide(repo, orch, a2["approvalId"], "approve", OFFICER, "r2")
    assert r2["approval"]["state"] == "CONFLICT"
    # submitting an old draft after stock moved produces a new revision instead
    p3 = workflow.create_plan(repo, "snow-07-C-closed", "ANT-A", "AMX500", OFFICER)
    a3 = workflow.submit_for_review(repo, orch, p3["planId"], 1, p3["planHash"], OFFICER)
    assert a3["state"] == "IN_REVIEW"


def test_stale_draft_gets_new_revision(repo):
    orch = workflow.LocalOrchestrator()
    old = workflow.create_plan(repo, "snow-07-C-closed", "ANT-A", "AMX500", OFFICER)
    _approve_flow(repo, request_id="other")
    with pytest.raises(ApiError) as e:
        workflow.submit_for_review(repo, orch, old["planId"], 1, old["planHash"], OFFICER)
    assert e.value.code == "stale_proposal" and e.value.extra["latestRevision"] == 2


def test_dispatch_and_receive(repo):
    orch, plan, apv, res = _approve_flow(repo)
    tid = res["transfers"][0]["transferId"]
    workflow.dispatch(repo, tid, OFFICER)
    b = repo.get("FAC#ANT-B", "POS#AMX500#L17")
    assert b["onHand"] == 1200 and b["reserved"] == 200
    workflow.receive(repo, tid, OFFICER)
    a = repo.get("FAC#ANT-A", "POS#AMX500#L17")
    assert a["onHand"] == 1200 and a["available"] == 1200
    with pytest.raises(ApiError):
        workflow.receive(repo, tid, OFFICER)  # credited once


def test_overview(repo):
    ov = service.overview(repo, "snow-07", "AMX500")
    a = next(f for f in ov["facilities"] if f["facilityId"] == "ANT-A")
    assert a["status"] == "critical"
    assert ov["counts"]["critical"] >= 3
    base = service.overview(repo, "baseline", "AMX500")
    assert next(f for f in base["facilities"] if f["facilityId"] == "ANT-A")["status"] == "ok"
