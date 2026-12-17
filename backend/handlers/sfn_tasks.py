"""Step Functions task handlers for the approval workflow."""
from __future__ import annotations

from continuum import workflow
from continuum.repo import get_repo


def register_review(event, context=None):
    """Callback task: park the task token on the approval item (server side only)."""
    repo = get_repo()
    repo.transact([{"update": (f"APPROVAL#{event['approvalId']}", "META"), "mustExist": True,
                    "set": {"taskToken": event["taskToken"], "reviewRegisteredAt": workflow.now_iso()}}])
    return {"registered": True}


def reserve(event, context=None):
    """Execution role: recheck inventory and reserve in one DynamoDB transaction."""
    return workflow.reserve(get_repo(), event["approvalId"], executor="step-functions")


def expire(event, context=None):
    repo = get_repo()
    a = repo.get(f"APPROVAL#{event['approvalId']}", "META")
    if a and a["state"] == "IN_REVIEW":
        repo.transact([
            {"update": (a["pk"], "META"), "expect": {"state": "IN_REVIEW"}, "set": {"state": "EXPIRED"}},
            {"update": (f"PLAN#{a['planId']}", f"REV#{a['revision']:03d}"), "set": {"state": "EXPIRED"}},
            {"update": ("IDX#PLAN", a["planId"]), "set": {"state": "EXPIRED"}},
            workflow.audit("APPROVAL_EXPIRED", "step-functions", {"approvalId": a["approvalId"]}, ["Step Functions"]),
        ])
    return {"status": "EXPIRED"}
