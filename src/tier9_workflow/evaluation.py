"""Deterministic post-generation checks that run before output release."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .models import EvaluationCheck, EvaluationReport, ProviderResult, ValidationError


@dataclass(frozen=True)
class EvaluationConfig:
    blocked_terms: tuple[str, ...]
    max_output_chars: int
    required_prefix: str | None

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "EvaluationConfig":
        blocked = payload.get("blocked_terms", [])
        if not isinstance(blocked, list) or not all(
            isinstance(item, str) and item.strip() for item in blocked
        ):
            raise ValidationError("evaluation.blocked_terms must be a string list")

        max_chars = payload.get("max_output_chars", 2000)
        if not isinstance(max_chars, int) or isinstance(max_chars, bool) or max_chars < 1:
            raise ValidationError("evaluation.max_output_chars must be a positive integer")

        prefix = payload.get("required_prefix")
        if prefix is not None and (not isinstance(prefix, str) or not prefix):
            raise ValidationError("evaluation.required_prefix must be a non-empty string or null")

        return cls(
            blocked_terms=tuple(item.lower() for item in blocked),
            max_output_chars=max_chars,
            required_prefix=prefix,
        )


class OutputEvaluator:
    def __init__(self, config: EvaluationConfig) -> None:
        self.config = config

    def evaluate(self, result: ProviderResult) -> EvaluationReport:
        output = result.output_text
        checks = (
            EvaluationCheck("nonempty_output", bool(output.strip()), "output must not be empty"),
            EvaluationCheck(
                "output_length",
                len(output) <= self.config.max_output_chars,
                f"output must be at most {self.config.max_output_chars} characters",
            ),
            EvaluationCheck(
                "blocked_terms",
                not any(term in output.lower() for term in self.config.blocked_terms),
                "output must not contain configured blocked terms",
            ),
            EvaluationCheck(
                "required_prefix",
                self.config.required_prefix is None
                or output.startswith(self.config.required_prefix),
                "output must use the configured demonstration prefix",
            ),
        )
        return EvaluationReport(
            passed=all(check.passed for check in checks),
            checks=checks,
        )

