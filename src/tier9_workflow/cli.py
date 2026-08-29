"""Command-line interface for the local reference workflow."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .approval import HumanApprovalGate
from .audit import JsonlAuditLogger
from .engine import ControlledWorkflow
from .evaluation import EvaluationConfig, OutputEvaluator
from .models import Approval, ValidationError, WorkflowRequest, WorkflowStatus
from .policy import PolicyConfig, PolicyEngine
from .providers import DeterministicDemoProvider


EXIT_CODES = {
    WorkflowStatus.COMPLETED: 0,
    WorkflowStatus.AWAITING_APPROVAL: 2,
    WorkflowStatus.REJECTED: 3,
    WorkflowStatus.DENIED: 4,
    WorkflowStatus.FAILED_SAFE: 5,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the Tier9AI controlled workflow reference locally."
    )
    parser.add_argument("--request", type=Path, required=True, help="Request JSON file")
    parser.add_argument(
        "--approval", type=Path, help="Optional human approval JSON file"
    )
    parser.add_argument(
        "--policy",
        type=Path,
        default=Path("config/policy.example.json"),
        help="Policy and evaluation configuration JSON file",
    )
    parser.add_argument(
        "--audit",
        type=Path,
        default=Path("artifacts/audit.jsonl"),
        help="Append-only JSONL audit destination",
    )
    parser.add_argument("--pretty", action="store_true", help="Pretty-print result JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        request_payload = _read_json(args.request)
        config_payload = _read_json(args.policy)
        approval_payload = _read_json(args.approval) if args.approval else None

        request = WorkflowRequest.from_dict(request_payload)
        approval = Approval.from_dict(approval_payload) if approval_payload else None
        policy_config = PolicyConfig.from_dict(_object_at(config_payload, "policy"))
        evaluation_config = EvaluationConfig.from_dict(
            _object_at(config_payload, "evaluation")
        )
    except (OSError, json.JSONDecodeError, ValidationError, KeyError) as exc:
        print(json.dumps({"status": "invalid_input", "message": str(exc)}))
        return 64

    workflow = ControlledWorkflow(
        policy=PolicyEngine(policy_config),
        approval_gate=HumanApprovalGate(),
        provider=DeterministicDemoProvider(),
        evaluator=OutputEvaluator(evaluation_config),
        audit=JsonlAuditLogger(args.audit),
    )
    result = workflow.run(request, approval)
    indent = 2 if args.pretty else None
    print(json.dumps(result.to_dict(), indent=indent, sort_keys=True))
    return EXIT_CODES[result.status]


def _read_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValidationError(f"{path} must contain a JSON object")
    return payload


def _object_at(payload: dict[str, Any], key: str) -> dict[str, Any]:
    value = payload[key]
    if not isinstance(value, dict):
        raise ValidationError(f"{key} must be a JSON object")
    return value


if __name__ == "__main__":
    sys.exit(main())

