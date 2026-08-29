"""A structured human approval gate with explicit pending and denied states."""

from __future__ import annotations

from dataclasses import dataclass

from .models import Approval, WorkflowRequest


@dataclass(frozen=True)
class ApprovalDecision:
    accepted: bool
    pending: bool
    reason: str


class HumanApprovalGate:
    def check(
        self,
        request: WorkflowRequest,
        approval: Approval | None,
        required: bool,
    ) -> ApprovalDecision:
        if not required:
            return ApprovalDecision(True, False, "approval_not_required")
        if approval is None:
            return ApprovalDecision(False, True, "approval_missing")
        if approval.request_id != request.request_id:
            return ApprovalDecision(False, False, "approval_request_mismatch")
        if approval.decision == "denied":
            return ApprovalDecision(False, False, "approval_denied")
        return ApprovalDecision(True, False, "approval_verified")

