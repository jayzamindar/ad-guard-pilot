"""Pydantic v2 domain and security contracts for Ad Guard Pilot."""

from __future__ import annotations

from ad_guard_pilot.models.actions import ACTION_RISK_TIER, ActionType, RiskTier
from ad_guard_pilot.models.audit import AuditEvent, CitationSpan
from ad_guard_pilot.models.plans import (
    MAX_A2A_HOP_COUNT,
    MAX_PLAN_TTL_SECONDS,
    A2ATaskEnvelope,
    HITLCheckpoint,
    RemediationPlan,
)
from ad_guard_pilot.models.telemetry import (
    BriefNomenclaturePayload,
    CampaignTelemetry,
    StrictDecimal,
    quantize_usd,
)

# Backward-compatibility aliases
AdActionType = ActionType
AdRemediationPlan = RemediationPlan

__all__ = [
    "ACTION_RISK_TIER",
    "A2ATaskEnvelope",
    "ActionType",
    "AdActionType",
    "AdRemediationPlan",
    "AuditEvent",
    "BriefNomenclaturePayload",
    "CampaignTelemetry",
    "CitationSpan",
    "HITLCheckpoint",
    "MAX_A2A_HOP_COUNT",
    "MAX_PLAN_TTL_SECONDS",
    "RemediationPlan",
    "RiskTier",
    "StrictDecimal",
    "quantize_usd",
]
