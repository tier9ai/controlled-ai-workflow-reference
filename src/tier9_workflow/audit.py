"""Append-only JSONL audit events with content-minimizing fingerprints."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4


class AuditSink(Protocol):
    def emit(
        self,
        run_id: str,
        request_id: str,
        event_type: str,
        details: dict[str, Any],
    ) -> None:
        """Persist one audit event or raise if durability cannot be established."""


class JsonlAuditLogger:
    def __init__(self, path: Path) -> None:
        self.path = path

    def emit(
        self,
        run_id: str,
        request_id: str,
        event_type: str,
        details: dict[str, Any],
    ) -> None:
        event = {
            "event_id": str(uuid4()),
            "occurred_at": datetime.now(UTC).isoformat(),
            "run_id": run_id,
            "request_id": request_id,
            "event_type": event_type,
            "details": details,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, sort_keys=True) + "\n")


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

