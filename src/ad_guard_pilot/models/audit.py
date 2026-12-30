"""Audit ledger event and RAG citation contracts."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ad_guard_pilot.models.actions import ActionType


class AuditEvent(BaseModel):
    """Append-only hash-chained audit ledger entry."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: str = Field(min_length=1, max_length=128)
    tenant_id: str = Field(min_length=1, max_length=64)
    plan_id: str = Field(min_length=1, max_length=128)
    action_type: ActionType
    outcome: Literal["ALLOWED", "BLOCKED", "QUARANTINED", "PENDING_HITL", "EXECUTED", "COMPENSATED"]
    actor_id: str = Field(min_length=1, max_length=128)
    prev_hash: str = Field(min_length=64, max_length=64)
    entry_hash: str = Field(min_length=64, max_length=64)
    hmac_key_id: str = Field(default="primary", min_length=1, max_length=64)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    details: dict[str, Any] = Field(default_factory=dict)


class CitationSpan(BaseModel):
    """Grounded RAG citation span with NFKC character offsets."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    doc_id: str = Field(min_length=1, max_length=128)
    section: str = Field(min_length=1, max_length=128)
    chunk_hash: str = Field(min_length=8, max_length=128)
    start_offset: int = Field(ge=0)
    end_offset: int = Field(ge=0)
    reranker_score: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _validate_offsets(self) -> CitationSpan:
        if self.end_offset < self.start_offset:
            raise ValueError("end_offset must be >= start_offset")
        return self
