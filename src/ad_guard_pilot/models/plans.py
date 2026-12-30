"""Remediation plan, HITL checkpoint, and A2A envelope contracts."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ad_guard_pilot.models.actions import ActionType
from ad_guard_pilot.models.telemetry import StrictDecimal, quantize_usd

MAX_PLAN_TTL_SECONDS = 300
MAX_A2A_HOP_COUNT = 5


class RemediationPlan(BaseModel):
    """Signed, time-bounded remediation plan with deterministic rollback."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    plan_id: str = Field(min_length=1, max_length=128)
    tenant_id: str = Field(min_length=1, max_length=64)
    client_id: str = Field(min_length=1, max_length=64)
    action_type: ActionType
    target_campaign_id: str = Field(min_length=1, max_length=128)
    delta_amount_usd: StrictDecimal
    total_budget_cap_usd: StrictDecimal
    risk_tier: int = Field(ge=1, le=5)
    requires_hitl: bool
    idempotency_key: str = Field(min_length=8, max_length=128)
    rationale: str = Field(min_length=1, max_length=2000)
    execution_payload: dict[str, Any]
    rollback_payload: dict[str, Any]
    issued_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime
    signature: str | None = None
    hmac_key_id: str = Field(default="primary", min_length=1, max_length=64)

    @field_validator("delta_amount_usd", "total_budget_cap_usd")
    @classmethod
    def _quantize_amounts(cls, value: Decimal) -> Decimal:
        return quantize_usd(value)

    @model_validator(mode="after")
    def _validate_ttl_and_cap(self) -> RemediationPlan:
        if self.total_budget_cap_usd < Decimal("0.00"):
            raise ValueError("total_budget_cap_usd must be non-negative")
        ttl = (self.expires_at - self.issued_at).total_seconds()
        if ttl <= 0:
            raise ValueError("expires_at must be strictly after issued_at")
        if ttl > MAX_PLAN_TTL_SECONDS:
            raise ValueError(f"RemediationPlan TTL ({ttl}s) exceeds {MAX_PLAN_TTL_SECONDS}s ceiling")
        return self


class HITLCheckpoint(BaseModel):
    """Human-in-the-loop approval checkpoint with separation of duties."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    checkpoint_id: str = Field(min_length=1, max_length=128)
    plan_id: str = Field(min_length=1, max_length=128)
    tenant_id: str = Field(min_length=1, max_length=64)
    requested_by: str = Field(min_length=1, max_length=128)
    approved_by: str | None = None
    status: Literal["PENDING_APPROVAL", "APPROVED", "REJECTED", "EXPIRED"] = "PENDING_APPROVAL"
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime

    @model_validator(mode="after")
    def _validate_sod(self) -> HITLCheckpoint:
        if self.approved_by is not None and self.approved_by == self.requested_by:
            raise ValueError("Separation of duties violation: approver cannot equal requester")
        return self


class A2ATaskEnvelope(BaseModel):
    """Agent-to-Agent dispatch envelope bounded by hop count and attenuated scopes."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    task_id: str = Field(min_length=1, max_length=128)
    parent_trace_id: str = Field(min_length=1, max_length=128)
    tenant_id: str = Field(min_length=1, max_length=64)
    source_agent: str = Field(min_length=1, max_length=128)
    target_agent: str = Field(min_length=1, max_length=128)
    hop_count: int = Field(ge=0, le=MAX_A2A_HOP_COUNT)
    attenuated_scopes: tuple[str, ...]
    payload: dict[str, Any]
    issued_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
