"""Run the workflow against the DynamoDB implementation (moto-emulated)."""
import os

import pytest

moto = pytest.importorskip("moto")


@pytest.fixture()
def drepo(monkeypatch):
    monkeypatch.setenv("CONTINUUM_TEST_RESET", "1")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with moto.mock_aws():
        import boto3
        boto3.client("dynamodb").create_table(
            TableName="t", BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[{"AttributeName": n, "AttributeType": "S"} for n in ("pk", "sk", "gsi1pk", "gsi1sk")],
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
            GlobalSecondaryIndexes=[{"IndexName": "gsi1", "Projection": {"ProjectionType": "ALL"},
                                     "KeySchema": [{"AttributeName": "gsi1pk", "KeyType": "HASH"},
                                                   {"AttributeName": "gsi1sk", "KeyType": "RANGE"}]}])
        from continuum import workflow
        from continuum.repo import DynamoRepo
        r = DynamoRepo("t")
        workflow.reset(r)
        yield r


def test_dynamo_end_to_end(drepo):
    from continuum import service, workflow
    ov = service.overview(drepo, "snow-07", "AMX500")
    assert next(f for f in ov["facilities"] if f["facilityId"] == "ANT-A")["status"] == "critical"
    orch = workflow.LocalOrchestrator()
    o = "officer.anantnag"
    p1 = workflow.create_plan(drepo, "snow-07-C-closed", "ANT-A", "AMX500", o)
    p2 = workflow.create_plan(drepo, "snow-07-C-closed", "ANT-A", "AMX500", o)
    a1 = workflow.submit_for_review(drepo, orch, p1["planId"], 1, p1["planHash"], o)
    a2 = workflow.submit_for_review(drepo, orch, p2["planId"], 1, p2["planHash"], o)
    r1 = workflow.decide(drepo, orch, a1["approvalId"], "approve", o, "rq1")
    assert r1["approval"]["state"] == "RESERVED"
    lot = drepo.get("FAC#ANT-B", "POS#AMX500#L17")
    assert lot["reserved"] == 1400 and lot["available"] == 1000 and lot["version"] == 2
    assert workflow.decide(drepo, orch, a1["approvalId"], "approve", o, "rq1")["replayed"]
    assert drepo.get("FAC#ANT-B", "POS#AMX500#L17")["reserved"] == 1400
    assert workflow.decide(drepo, orch, a2["approvalId"], "approve", o, "rq2")["approval"]["state"] == "CONFLICT"
    tid = r1["approval"]["transferIds"][0]
    workflow.dispatch(drepo, tid, o)
    workflow.receive(drepo, tid, o)
    assert drepo.get("FAC#ANT-A", "POS#AMX500#L17")["onHand"] == 1200
    assert len(drepo.query("AUDIT", newest_first=True, limit=5)) == 5


def test_india_procurement_credits_once(drepo):
    from continuum import national as ops
    from continuum.service import ApiError
    scope={"facilityId":"FAC-369-001","productId":"AMX500","delay":4}
    planner={"id":"p","role":"planner"}
    reviewer={"id":"r","role":"reviewer"}
    buyer={"id":"b","role":"procurement"}
    receiver={"id":"a","role":"receiver"}
    before=ops.evaluate(drepo,planner,scope)
    scope["closed"]=[s["segmentId"] for s in before["candidates"]]
    trial=ops.evaluate(drepo,planner,scope)
    units=trial["requisition"]
    assert units>0 and not trial["proposed"]
    plan=ops.create(drepo,planner,{**scope,"previewId":trial["previewId"],"requestId":"draft-1"})
    def transition(role,cmd,version):
        return ops.transition(drepo,role,{"action":cmd,"id":plan["id"],"version":version,
                               "reason":"No open lanes","requestId":"test-"+cmd})
    transition(planner,"submit",1)
    assert transition(reviewer,"approve",2)["status"]=="REQUISITIONED"
    ordered=ops.evaluate(drepo,planner,scope)
    assert ordered["requisition"]==0 and ordered["position"]["onOrder"]==units
    assert ordered["position"]["available"]==trial["position"]["available"]
    for cmd in ["acknowledge","ship"]:
        ops.advance_order(drepo,buyer,{"action":cmd,"id":plan["id"],"requestId":"test-"+cmd})
    receipt={"action":"accept","id":plan["id"],"requestId":"receipt-1"}
    with pytest.raises(ApiError):
        ops.advance_order(drepo,receiver,receipt)
    for _ in range(2):
        ops.advance_order(drepo,receiver,{**receipt,"verified":True})
    after=ops.evaluate(drepo,planner,scope)
    assert after["position"]["onOrder"]==0
    assert after["position"]["available"]==units+trial["position"]["available"]


def test_india_dynamo_transfer(drepo):
    from continuum import national as ops
    scope={"facilityId":"FAC-369-001","productId":"AMX500","delay":4}
    planner={"id":"p","role":"planner"}
    trial=ops.evaluate(drepo,planner,scope)
    plan=ops.create(drepo,planner,{**scope,"previewId":trial["previewId"],"requestId":"draft-1"})
    for cmd,person in [("submit",planner),("approve",{"id":"r","role":"reviewer"}),
                       ("dispatch",{"id":"d","role":"dispatcher"}),("receive",{"id":"w","role":"receiver"})]:
        plan=ops.transition(drepo,person,{"action":cmd,"id":plan["id"],"version":plan["version"],
                            "reason":"Test supply movement","requestId":"test-"+cmd,
                            "received":sum(row["units"] for row in trial["proposed"]),"held":0,"condition":"good"})
    assert plan["status"]=="RECEIVED"
    assert not ops.evaluate(drepo,planner,scope)["proposed"]
