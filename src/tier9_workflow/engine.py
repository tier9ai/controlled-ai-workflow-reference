"""Orchestrates controls and suppresses output whenever a boundary fails."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from .approval import HumanApprovalGate
from .audit import AuditSink, fingerprint
from .evaluation import OutputEvaluator
from .models import Approval, WorkflowRequest, WorkflowResult, WorkflowStatus
from .policy import PolicyEngine
from .providers import Provider


class ControlledWorkflow:
    def __init__(
        self,
        policy: PolicyEngine,
        approval_gate: HumanApprovalGate,
        provider: Provider,
        evaluator: OutputEvaluator,
        audit: AuditSink,
    ) -> None:
        self.policy = policy
        self.approval_gate = approval_gate
        self.provider = provider
        self.evaluator = evaluator
        self.audit = audit

    def run(
        self,
        request: WorkflowRequest,
        approval: Approval | None = None,
    ) -> WorkflowResult:
        run_id = str(uuid4())

        if not self._audit(
            run_id,
            request.request_id,
            "intake_received",
            {
                "task_type": request.task_type,
                "requester": request.requester,
                "data_classification": request.data_classification,
                "input_chars": len(request.input_text),
                "input_sha256": fingerprint(request.input_text),
            },
        ):
            return self._failed_safe(run_id, request.request_id, "Audit logging unavailable.")

        policy_decision = self.policy.evaluate(request)
        if not self._audit(
            run_id,
            request.request_id,
            "policy_evaluated",
            {
                "allowed": policy_decision.allowed,
                "reasons": list(policy_decision.reasons),
                "approval_required": policy_decision.approval_required,
            },
        ):
            return self._failed_safe(run_id, request.request_id, "Audit logging unavailable.")

        if not policy_decision.allowed:
            self._audit(
                run_id,
                request.request_id,
                "request_rejected",
                {"reasons": list(policy_decision.reasons)},
            )
            return WorkflowResult(
                run_id=run_id,
                request_id=request.request_id,
                status=WorkflowStatus.REJECTED,
                message="Request rejected by intake policy.",
            )

        approval_decision = self.approval_gate.check(
            request,
            approval,
            policy_decision.approval_required,
        )
        if not approval_decision.accepted:
            event_type = "approval_pending" if approval_decision.pending else "approval_denied"
            if not self._audit(
                run_id,
                request.request_id,
                event_type,
                {"reason": approval_decision.reason},
            ):
                return self._failed_safe(run_id, request.request_id, "Audit logging unavailable.")
            return WorkflowResult(
                run_id=run_id,
                request_id=request.request_id,
                status=(
                    WorkflowStatus.AWAITING_APPROVAL
                    if approval_decision.pending
                    else WorkflowStatus.DENIED
                ),
                message=(
                    "A matching human approval record is required."
                    if approval_decision.pending
                    else "Request was not approved for provider execution."
                ),
            )

        if not self._audit(
            run_id,
            request.request_id,
            "approval_accepted",
            {
                "approval_mode": (
                    "human" if policy_decision.approval_required else "not_required"
                ),
                "approver": approval.approver if approval else None,
            },
        ):
            return self._failed_safe(run_id, request.request_id, "Audit logging unavailable.")

        if not self._audit(
            run_id,
            request.request_id,
            "provider_started",
            {"provider_boundary": type(self.provider).__name__},
        ):
            return self._failed_safe(run_id, request.request_id, "Audit logging unavailable.")

        try:
            provider_result = self.provider.generate(request)
        except Exception as exc:  # Provider adapters are an external trust boundary.
            self._audit(
                run_id,
                request.request_id,
                "provider_failed",
                {"error_type": type(exc).__name__},
            )
            return self._failed_safe(
                run_id,
                request.request_id,
                "Provider execution failed; no output was released.",
            )

        if not self._audit(
            run_id,
            request.request_id,
            "provider_completed",
            {
                "provider_id": provider_result.provider_id,
                "output_chars": len(provider_result.output_text),
                "output_sha256": fingerprint(provider_result.output_text),
            },
        ):
            return self._failed_safe(run_id, request.request_id, "Audit logging unavailable.")

        report = self.evaluator.evaluate(provider_result)
        if not self._audit(
            run_id,
            request.request_id,
            "output_evaluated",
            {
                "passed": report.passed,
                "checks": [
                    {"name": check.name, "passed": check.passed}
                    for check in report.checks
                ],
            },
        ):
            return self._failed_safe(run_id, request.request_id, "Audit logging unavailable.")

        if not report.passed:
            self._audit(
                run_id,
                request.request_id,
                "output_suppressed",
                {"reason": "evaluation_failed"},
            )
            return WorkflowResult(
                run_id=run_id,
                request_id=request.request_id,
                status=WorkflowStatus.FAILED_SAFE,
                message="Output failed evaluation and was not released.",
                evaluation=report,
            )

        if not self._audit(
            run_id,
            request.request_id,
            "output_released",
            {"evaluation_passed": True},
        ):
            return self._failed_safe(run_id, request.request_id, "Audit logging unavailable.")

        return WorkflowResult(
            run_id=run_id,
            request_id=request.request_id,
            status=WorkflowStatus.COMPLETED,
            message="Workflow completed and evaluated output was released.",
            output_text=provider_result.output_text,
            evaluation=report,
        )

    def _audit(
        self,
        run_id: str,
        request_id: str,
        event_type: str,
        details: dict[str, Any],
    ) -> bool:
        try:
            self.audit.emit(run_id, request_id, event_type, details)
        except Exception:
            return False
        return True

    @staticmethod
    def _failed_safe(run_id: str, request_id: str, message: str) -> WorkflowResult:
        return WorkflowResult(
            run_id=run_id,
            request_id=request_id,
            status=WorkflowStatus.FAILED_SAFE,
            message=message,
        )

