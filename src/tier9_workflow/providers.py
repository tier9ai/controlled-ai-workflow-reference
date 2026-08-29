"""Provider boundary and a deterministic, no-network demonstration adapter."""

from __future__ import annotations

from typing import Protocol

from .models import ProviderResult, WorkflowRequest


class Provider(Protocol):
    def generate(self, request: WorkflowRequest) -> ProviderResult:
        """Return provider output or raise an exception handled by the workflow."""


class DeterministicDemoProvider:
    """A local adapter for control-flow demonstrations; it is not an AI model."""

    provider_id = "deterministic-demo-v1"

    def generate(self, request: WorkflowRequest) -> ProviderResult:
        normalized = " ".join(request.input_text.split())
        if request.task_type == "summarize":
            body = normalized[:320]
            if len(normalized) > 320:
                body += "…"
            output = f"DEMO OUTPUT\nSummary: {body}"
        elif request.task_type == "classify":
            output = "DEMO OUTPUT\nClassification: review-required"
        elif request.task_type == "draft_response":
            output = f"DEMO OUTPUT\nDraft: Thank you for the request. {normalized[:240]}"
        else:
            raise ValueError("Unsupported task type reached provider boundary")

        return ProviderResult(output_text=output, provider_id=self.provider_id)

