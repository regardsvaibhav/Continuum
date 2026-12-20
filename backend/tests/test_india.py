import json
import pytest

from continuum import national as n, ontology, service, workflow
from continuum.repo import LocalRepo
from continuum.service import ApiError
from handlers import national as api

SCOPE = {"facilityId": "FAC-369-001", "productId": "AMX500", "delay": 4}
PLANNER = {"id": "a", "role": "planner"}
REVIEW = {"id": "b", "role": "reviewer"}


def draft(r):
    a = n.evaluate(r, PLANNER, SCOPE)
    return n.create(r, PLANNER, {**SCOPE, "previewId": a["previewId"], "requestId": "start-0001"})


def act(r, user, p, cmd, **fields):
    return n.transition(
        r,
        user,
        {
            "id": p["id"],
            "version": p["version"],
            "requestId": cmd + "-000000",
            "action": cmd,
            "reason": "Operational test",
            **fields,
        },
    )


def test_region_and_identity(monkeypatch):
    r = LocalRepo()
    monkeypatch.setattr(api, "get_repo", lambda: r)
    monkeypatch.setenv("CONTINUUM_LOCAL", "1")
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "test")
    ev = {
        "requestContext": {"http": {"method": "GET"}},
        "rawPath": "/v2/overview",
        "headers": {"x-officer": "reviewer"},
    }
    assert api.handler(ev)["statusCode"] == 401
    ev["requestContext"]["authorizer"] = {
        "jwt": {"claims": {"sub": "me", "scope": "openid", "token_use": "access"}}
    }
    assert api.handler(ev)["statusCode"] == 403
    r.put({"pk": "PRINCIPAL", "sk": "me", "active": True, "role": "analyst", "stateCode": "18"})
    out = json.loads(api.handler(ev)["body"])
    assert out["person"]["role"] == "analyst"
    claims = ev["requestContext"]["authorizer"]["jwt"]["claims"]
    claims["scope"] = "aws.cognito.signin.user.admin"
    assert api.handler(ev)["statusCode"] == 200
    claims["token_use"] = "id"
    assert api.handler(ev)["statusCode"] == 401
    claims["token_use"] = "access"
    claims["scope"] = "profile"
    assert api.handler(ev)["statusCode"] == 401
    claims["scope"] = "openid"
    assert [x["stateCode"] for x in out["states"]] == ["18"]
    with pytest.raises(ApiError):
        n.evaluate(r, out["person"], SCOPE)
    assert api.handler({**ev, "rawPath": "/v2/admin/reset"})["statusCode"] == 404


def test_draft_and_commit():
    r = LocalRepo()
    p = draft(r)
    review = act(r, PLANNER, p, "submit")
    with pytest.raises(ApiError):
        act(r, PLANNER, review, "approve")
    with pytest.raises(ApiError):
        act(r, {**REVIEW, "id": "a"}, review, "approve")
    x = act(r, REVIEW, review, "approve")
    assert act(r, REVIEW, review, "approve") == x
    with pytest.raises(ApiError):
        act(r, REVIEW, review, "approve", reason="different")
    assert x["status"] == "RESERVED"
    assert n.evaluate(r, PLANNER, SCOPE)["proposed"] == []
    ship = act(r, {"id": "d", "role": "dispatcher"}, x, "dispatch")
    assert n.evaluate(r, PLANNER, SCOPE)["proposed"] == []
    total = sum(l["units"] for l in x["preview"]["proposed"])
    receipt = act(
        r, {"id": "r", "role": "receiver"}, ship, "receive", received=total - 1, held=0, condition="damaged"
    )
    assert receipt["status"] == "HELD"
    assert r.get("DISCREPANCY", x["id"])["missing"] == 1
    b = n.balance(r, SCOPE["facilityId"], SCOPE["productId"])
    assert b["credit"] == 0 and b["held"] == total - 1
    act(r, {"id": "q", "role": "quality"}, receipt, "release")
    assert n.balance(r, SCOPE["facilityId"], SCOPE["productId"])["credit"] == total - 1


def test_stale_and_cancel():
    r = LocalRepo()
    review = act(r, PLANNER, draft(r), "submit")
    line = review["preview"]["proposed"][0]
    r.transact([n.amend(line["from"], "AMX500", n.balance(r, line["from"], "AMX500"), outbound=1)])
    with pytest.raises(ApiError):
        act(r, REVIEW, review, "approve")
    r = LocalRepo()
    x = act(r, REVIEW, act(r, PLANNER, draft(r), "submit"), "approve")
    act(r, PLANNER, x, "cancel")
    assert n.evaluate(r, PLANNER, SCOPE)["proposed"]


def test_builder_and_recall():
    r = LocalRepo()
    s = {"id": "s", "role": "steward"}
    rule = ontology.define(
        r, s, {"name": "LowStock", "kind": "rule", "spec": {"metric": "reserveGap", "threshold": 100}}
    )
    with pytest.raises(ApiError):
        ontology.publish(r, s, {"key": rule["sk"]})
    ontology.publish(r, REVIEW, {"key": rule["sk"]})
    body = api.handle(r, PLANNER, "POST", "evaluate", SCOPE)
    assert body["derived"]["alerts"][0]["name"] == "LowStock"
    recall = {"requestId": "recall-1", "reason": "quality hold"}
    with pytest.raises(ApiError):
        api.handle(r, PLANNER, "POST", "recall", recall)
    result = api.handle(r, {"id": "q", "role": "quality"}, "POST", "recall", recall)
    assert result["availableUnits"] == 0 and result["heldUnits"] + result["inTransitUnits"] == 10000


def test_no_fake_steering(monkeypatch):
    monkeypatch.delenv("FORECAST_QUEUE", raising=False)
    r = LocalRepo()
    run = api.handle(r, PLANNER, "POST", "forecast", {**SCOPE, "note": "Higher demand tomorrow"})
    assert run["result"]["steering"] == "unavailable"
    with pytest.raises(ApiError):
        n.evaluate(r, PLANNER, {**SCOPE, "forecastId": run["id"], "branch": "steered"})
    for d in (float("inf"), -1, True, 35):
        with pytest.raises(ApiError):
            n.evaluate(r, PLANNER, {**SCOPE, "delay": d})


def test_srinagar_lot_and_interrupted_callback():
    r = LocalRepo()
    workflow.reset(r)
    sc = service.normalize_scenario(
        {"segmentDelays": {"NH44-BANIHAL": 7}, "demandOverrides": {"SGR-1|PCM500": 2000}}
    )
    plan = service.plan_transfers(r, sc, "SGR-1", "PCM500")
    assert sum(x["units"] for x in plan["proposed"]) == 9000
    assert plan["reserveGapUnits"] == 2450

    class Fail(workflow.LocalOrchestrator):
        def resume(self, repo, approval):
            raise TimeoutError()

    o = Fail()
    p = workflow.create_plan(r, "snow-07", "ANT-A", "AMX500", "planner.anantnag")
    a = workflow.submit_for_review(r, o, p["planId"], 1, p["planHash"], "planner.anantnag")
    args = (a["approvalId"], "approve", "officer.anantnag", "retry")
    with pytest.raises(TimeoutError):
        workflow.decide(r, o, *args)
    decision = workflow.decide(r, workflow.LocalOrchestrator(), *args)
    assert decision["approval"]["state"] == "RESERVED"
    assert not service.plan_transfers(r, service.normalize_scenario("snow-07"), "ANT-A", "AMX500")["proposed"]
    t = decision["transfers"][0]
    workflow.dispatch(r, t["transferId"], "officer.anantnag")
    workflow.receive(r, t["transferId"], "officer.anantnag", condition="damaged")
    lot = next(x for x in service.get_position(r, "ANT-A", "AMX500")["lots"] if x["lotId"] == t["lot"])
    assert lot["held"] == t["units"] and lot["available"] == 0
