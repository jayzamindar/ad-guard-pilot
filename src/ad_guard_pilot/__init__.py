"""Ad Guard Pilot package root with backward-compatibility shims."""

from __future__ import annotations

from ad_guard_pilot.config import Settings, get_settings, validate_production_secrets
from ad_guard_pilot.models import (
    ActionType,
    AdActionType,
    AdRemediationPlan,
    AuditEvent,
    BriefNomenclaturePayload,
    CampaignTelemetry,
    CitationSpan,
    HITLCheckpoint,
    RemediationPlan,
    RiskTier,
)

__version__ = "1.0.2"

# Backward-compatibility shims for callers
PilotSettings = Settings

__all__ = [
    "ActionType",
    "AdActionType",
    "AdRemediationPlan",
    "AuditEvent",
    "BriefNomenclaturePayload",
    "CampaignTelemetry",
    "CitationSpan",
    "HITLCheckpoint",
    "PilotSettings",
    "RemediationPlan",
    "RiskTier",
    "Settings",
    "__version__",
    "get_settings",
    "validate_production_secrets",
]
