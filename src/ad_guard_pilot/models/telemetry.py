"""Strict Pydantic v2 telemetry and brief contracts for Ad Guard Pilot."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

StrictDecimal = Annotated[Decimal, Field(strict=True)]


def quantize_usd(value: Decimal) -> Decimal:
    """Validate finite Decimal and quantize to fixed 2-decimal USD scale."""
    if not value.is_finite():
        raise ValueError("USD amount must be finite (NaN/Infinity forbidden)")
    return value.quantize(Decimal("0.01"))


class CampaignTelemetry(BaseModel):
    """Immutable campaign pacing and CPA telemetry snapshot."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    tenant_id: str = Field(min_length=1, max_length=64)
    client_id: str = Field(min_length=1, max_length=64)
    campaign_id: str = Field(min_length=1, max_length=128)
    channel: str = Field(min_length=1, max_length=64)
    daily_budget_usd: StrictDecimal
    spend_to_date_usd: StrictDecimal
    cpa_usd: StrictDecimal
    target_cpa_usd: StrictDecimal
    impressions: int = Field(ge=0)
    clicks: int = Field(ge=0)
    conversions: int = Field(ge=0)
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("daily_budget_usd", "spend_to_date_usd", "cpa_usd", "target_cpa_usd")
    @classmethod
    def _validate_non_negative_usd(cls, value: Decimal) -> Decimal:
        quantized = quantize_usd(value)
        if quantized < Decimal("0.00"):
            raise ValueError("Telemetry USD amounts must be non-negative")
        return quantized


class BriefNomenclaturePayload(BaseModel):
    """Immutable media brief nomenclature validation payload."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    tenant_id: str = Field(min_length=1, max_length=64)
    client_id: str = Field(min_length=1, max_length=64)
    brief_id: str = Field(min_length=1, max_length=128)
    campaign_name: str = Field(min_length=1, max_length=256)
    dma_code: str = Field(min_length=2, max_length=32)
    objective: str = Field(min_length=1, max_length=64)
    planned_budget_usd: StrictDecimal

    @field_validator("planned_budget_usd")
    @classmethod
    def _validate_budget(cls, value: Decimal) -> Decimal:
        quantized = quantize_usd(value)
        if quantized <= Decimal("0.00"):
            raise ValueError("planned_budget_usd must be positive")
        return quantized
