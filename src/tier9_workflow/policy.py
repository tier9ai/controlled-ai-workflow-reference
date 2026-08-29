"""Deterministic intake policy checks executed before provider access."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .models import ValidationError, WorkflowRequest


@dataclass(frozen=True)
class PolicyConfig:
    allowed_task_types: frozenset[str]
    blocked_classifications: frozenset[str]
    blocked_terms: tuple[str, ...]
    human_approval_required: bool
    max_input_chars: int

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "PolicyConfig":
        allowed = payload.get("allowed_task_types")
        if not isinstance(allowed, list) or not allowed or not all(
            isinstance(item, str) and item.strip() for item in allowed
        ):
            raise ValidationError("policy.allowed_task_types must be a non-empty string list")

        blocked_classifications = payload.get("blocked_classifications", [])
        blocked_terms = payload.get("blocked_terms", [])
        if not _string_list(blocked_classifications):
            raise ValidationError("policy.blocked_classifications must be a string list")
        if not _string_list(blocked_terms):
            raise ValidationError("policy.blocked_terms must be a string list")

        max_chars = payload.get("max_input_chars", 4000)
        if not isinstance(max_chars, int) or isinstance(max_chars, bool) or max_chars < 1:
            raise ValidationError("policy.max_input_chars must be a positive integer")

        approval_required = payload.get("human_approval_required", True)
        if not isinstance(approval_required, bool):
            raise ValidationError("policy.human_approval_required must be a boolean")

        return cls(
            allowed_task_types=frozenset(item.strip() for item in allowed),
            blocked_classifications=frozenset(
                item.strip().lower() for item in blocked_classifications
            ),
            blocked_terms=tuple(item.strip().lower() for item in blocked_terms),
            human_approval_required=approval_required,
            max_input_chars=max_chars,
        )


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    reasons: tuple[str, ...]
    approval_required: bool


class PolicyEngine:
    def __init__(self, config: PolicyConfig) -> None:
        self.config = config

    def evaluate(self, request: WorkflowRequest) -> PolicyDecision:
        reasons: list[str] = []
        if request.task_type not in self.config.allowed_task_types:
            reasons.append("task_type_not_allowed")
        if request.data_classification in self.config.blocked_classifications:
            reasons.append("data_classification_blocked")
        if len(request.input_text) > self.config.max_input_chars:
            reasons.append("input_too_long")

        normalized_input = request.input_text.lower()
        if any(term in normalized_input for term in self.config.blocked_terms):
            reasons.append("blocked_term_detected")

        return PolicyDecision(
            allowed=not reasons,
            reasons=tuple(reasons),
            approval_required=self.config.human_approval_required,
        )


def _string_list(value: object) -> bool:
    return isinstance(value, list) and all(
        isinstance(item, str) and bool(item.strip()) for item in value
    )

