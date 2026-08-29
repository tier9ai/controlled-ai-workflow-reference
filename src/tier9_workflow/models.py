"""Typed domain models shared by each workflow control."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class ValidationError(ValueError):
    """Raised when an external JSON document does not match the expected shape."""


class WorkflowStatus(str, Enum):
    COMPLETED = "completed"
    REJECTED = "rejected"
    AWAITING_APPROVAL = "awaiting_approval"
    DENIED = "denied"
    FAILED_SAFE = "failed_safe"


@dataclass(frozen=True)
class WorkflowRequest:
    request_id: str
    task_type: str
    requester: str
    data_classification: str
    input_text: str
    metadata: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "WorkflowRequest":
        required = (
            "request_id",
            "task_type",
            "requester",
            "data_classification",
            "input_text",
        )
        missing = [key for key in required if not _nonempty_string(payload.get(key))]
        if missing:
            raise ValidationError(f"Missing or invalid request fields: {', '.join(missing)}")

        classification = payload["data_classification"]

        raw_metadata = payload.get("metadata", {})
        if not isinstance(raw_metadata, dict) or not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in raw_metadata.items()
        ):
            raise ValidationError("metadata must contain only string keys and values")

        return cls(
            request_id=payload["request_id"].strip(),
            task_type=payload["task_type"].strip(),
            requester=payload["requester"].strip(),
            data_classification=classification.strip().lower(),
            input_text=payload["input_text"],
            metadata=dict(raw_metadata),
        )


@dataclass(frozen=True)
class Approval:
    request_id: str
    decision: str
    approver: str
    reason: str
    decided_at: str

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "Approval":
        required = ("request_id", "decision", "approver", "reason", "decided_at")
        missing = [key for key in required if not _nonempty_string(payload.get(key))]
        if missing:
            raise ValidationError(f"Missing or invalid approval fields: {', '.join(missing)}")

        decision = payload["decision"].strip().lower()
        if decision not in {"approved", "denied"}:
            raise ValidationError("decision must be 'approved' or 'denied'")

        try:
            datetime.fromisoformat(payload["decided_at"].replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValidationError("decided_at must be an ISO 8601 timestamp") from exc

        return cls(
            request_id=payload["request_id"].strip(),
            decision=decision,
            approver=payload["approver"].strip(),
            reason=payload["reason"].strip(),
            decided_at=payload["decided_at"].strip(),
        )


@dataclass(frozen=True)
class ProviderResult:
    output_text: str
    provider_id: str


@dataclass(frozen=True)
class EvaluationCheck:
    name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class EvaluationReport:
    passed: bool
    checks: tuple[EvaluationCheck, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "checks": [asdict(check) for check in self.checks],
        }


@dataclass(frozen=True)
class WorkflowResult:
    run_id: str
    request_id: str
    status: WorkflowStatus
    message: str
    output_text: str | None = None
    evaluation: EvaluationReport | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "request_id": self.request_id,
            "status": self.status.value,
            "message": self.message,
            "output_text": self.output_text,
            "evaluation": self.evaluation.to_dict() if self.evaluation else None,
        }


def _nonempty_string(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())
