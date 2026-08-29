from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tier9_workflow.approval import HumanApprovalGate
from tier9_workflow.audit import JsonlAuditLogger
from tier9_workflow.engine import ControlledWorkflow
from tier9_workflow.evaluation import EvaluationConfig, OutputEvaluator
from tier9_workflow.models import (
    Approval,
    ProviderResult,
    ValidationError,
    WorkflowRequest,
    WorkflowStatus,
)
from tier9_workflow.policy import PolicyConfig, PolicyEngine


class SpyProvider:
    def __init__(self, output: str = "DEMO OUTPUT\nSummary: safe") -> None:
        self.output = output
        self.calls = 0

    def generate(self, request: WorkflowRequest) -> ProviderResult:
        self.calls += 1
        return ProviderResult(self.output, "spy-v1")


class ExplodingProvider(SpyProvider):
    def generate(self, request: WorkflowRequest) -> ProviderResult:
        self.calls += 1
        raise RuntimeError("sensitive provider detail")


class ExplodingAudit:
    def emit(self, run_id, request_id, event_type, details) -> None:
        raise OSError("audit store unavailable")


class WorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.audit_path = Path(self.tempdir.name) / "audit.jsonl"

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def request(self, **changes) -> WorkflowRequest:
        values = {
            "request_id": "req-001",
            "task_type": "summarize",
            "requester": "requester@example.com",
            "data_classification": "internal",
            "input_text": "A private source sentence that must not appear in the audit log.",
            "metadata": {"owner": "operations"},
        }
        values.update(changes)
        return WorkflowRequest(**values)

    def approval(self, **changes) -> Approval:
        values = {
            "request_id": "req-001",
            "decision": "approved",
            "approver": "reviewer@example.com",
            "reason": "Reviewed for demonstration",
            "decided_at": "2026-08-29T14:30:00Z",
        }
        values.update(changes)
        return Approval(**values)

    def workflow(
        self,
        provider,
        *,
        approval_required: bool = True,
        audit=None,
        blocked_output_terms: tuple[str, ...] = ("unsafe-token",),
    ) -> ControlledWorkflow:
        policy = PolicyConfig(
            allowed_task_types=frozenset({"summarize"}),
            blocked_classifications=frozenset({"restricted"}),
            blocked_terms=("secret-token",),
            human_approval_required=approval_required,
            max_input_chars=500,
        )
        evaluation = EvaluationConfig(
            blocked_terms=blocked_output_terms,
            max_output_chars=200,
            required_prefix="DEMO OUTPUT",
        )
        return ControlledWorkflow(
            policy=PolicyEngine(policy),
            approval_gate=HumanApprovalGate(),
            provider=provider,
            evaluator=OutputEvaluator(evaluation),
            audit=audit or JsonlAuditLogger(self.audit_path),
        )

    def audit_events(self) -> list[dict]:
        return [
            json.loads(line)
            for line in self.audit_path.read_text(encoding="utf-8").splitlines()
        ]

    def test_approved_request_releases_evaluated_output(self) -> None:
        provider = SpyProvider()
        result = self.workflow(provider).run(self.request(), self.approval())

        self.assertEqual(result.status, WorkflowStatus.COMPLETED)
        self.assertEqual(provider.calls, 1)
        self.assertIsNotNone(result.output_text)
        self.assertTrue(result.evaluation and result.evaluation.passed)
        self.assertEqual(
            [event["event_type"] for event in self.audit_events()],
            [
                "intake_received",
                "policy_evaluated",
                "approval_accepted",
                "provider_started",
                "provider_completed",
                "output_evaluated",
                "output_released",
            ],
        )

    def test_audit_log_excludes_request_and_output_text(self) -> None:
        provider = SpyProvider("DEMO OUTPUT\nSummary: private generated sentence")
        self.workflow(provider).run(self.request(), self.approval())

        raw_log = self.audit_path.read_text(encoding="utf-8")
        self.assertNotIn("private source sentence", raw_log)
        self.assertNotIn("private generated sentence", raw_log)
        self.assertIn("input_sha256", raw_log)
        self.assertIn("output_sha256", raw_log)

    def test_blocked_classification_never_calls_provider(self) -> None:
        provider = SpyProvider()
        result = self.workflow(provider).run(
            self.request(data_classification="restricted"), self.approval()
        )

        self.assertEqual(result.status, WorkflowStatus.REJECTED)
        self.assertEqual(provider.calls, 0)
        self.assertIsNone(result.output_text)

    def test_missing_classification_is_rejected_at_intake(self) -> None:
        payload = {
            "request_id": "req-001",
            "task_type": "summarize",
            "requester": "requester@example.com",
            "input_text": "Text without an explicit classification.",
        }

        with self.assertRaisesRegex(ValidationError, "data_classification"):
            WorkflowRequest.from_dict(payload)

    def test_missing_approval_never_calls_provider(self) -> None:
        provider = SpyProvider()
        result = self.workflow(provider).run(self.request())

        self.assertEqual(result.status, WorkflowStatus.AWAITING_APPROVAL)
        self.assertEqual(provider.calls, 0)

    def test_denied_approval_never_calls_provider(self) -> None:
        provider = SpyProvider()
        result = self.workflow(provider).run(
            self.request(), self.approval(decision="denied")
        )

        self.assertEqual(result.status, WorkflowStatus.DENIED)
        self.assertEqual(provider.calls, 0)

    def test_mismatched_approval_never_calls_provider(self) -> None:
        provider = SpyProvider()
        result = self.workflow(provider).run(
            self.request(), self.approval(request_id="different-request")
        )

        self.assertEqual(result.status, WorkflowStatus.DENIED)
        self.assertEqual(provider.calls, 0)

    def test_provider_error_fails_safe_without_leaking_error(self) -> None:
        provider = ExplodingProvider()
        result = self.workflow(provider).run(self.request(), self.approval())

        self.assertEqual(result.status, WorkflowStatus.FAILED_SAFE)
        self.assertEqual(provider.calls, 1)
        self.assertIsNone(result.output_text)
        self.assertNotIn("sensitive provider detail", result.message)
        self.assertNotIn(
            "sensitive provider detail",
            self.audit_path.read_text(encoding="utf-8"),
        )

    def test_failed_output_evaluation_suppresses_output(self) -> None:
        provider = SpyProvider("DEMO OUTPUT\nunsafe-token")
        result = self.workflow(provider).run(self.request(), self.approval())

        self.assertEqual(result.status, WorkflowStatus.FAILED_SAFE)
        self.assertIsNone(result.output_text)
        self.assertFalse(result.evaluation and result.evaluation.passed)
        self.assertIn(
            "output_suppressed",
            [event["event_type"] for event in self.audit_events()],
        )

    def test_audit_failure_prevents_provider_execution(self) -> None:
        provider = SpyProvider()
        result = self.workflow(provider, audit=ExplodingAudit()).run(
            self.request(), self.approval()
        )

        self.assertEqual(result.status, WorkflowStatus.FAILED_SAFE)
        self.assertEqual(provider.calls, 0)
        self.assertIsNone(result.output_text)

    def test_workflow_can_explicitly_disable_approval_gate(self) -> None:
        provider = SpyProvider()
        result = self.workflow(provider, approval_required=False).run(self.request())

        self.assertEqual(result.status, WorkflowStatus.COMPLETED)
        self.assertEqual(provider.calls, 1)


if __name__ == "__main__":
    unittest.main()
