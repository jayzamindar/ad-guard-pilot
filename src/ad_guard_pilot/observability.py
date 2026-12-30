"""Structured observability and telemetry hooks for Ad Guard Pilot."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TelemetryRecord(BaseModel):
    """Immutable structured observability event."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    service: str = "ad-guard-pilot"
    event_name: str = Field(min_length=1, max_length=128)
    tenant_id: str = Field(min_length=1, max_length=64)
    trace_id: str = Field(default="00000000000000000000000000000000", min_length=1, max_length=128)
    attributes: dict[str, Any] = Field(default_factory=dict)
    recorded_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


def emit_structured_event(
    *,
    event_name: str,
    tenant_id: str,
    trace_id: str = "00000000000000000000000000000000",
    attributes: dict[str, Any] | None = None,
) -> str:
    """Serialize a structured telemetry event as canonical UTF-8 JSON."""
    record = TelemetryRecord(
        event_name=event_name,
        tenant_id=tenant_id,
        trace_id=trace_id,
        attributes=attributes or {},
    )
    return json.dumps(record.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
