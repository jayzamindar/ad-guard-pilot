"""Deterministic guardrails package for Ad Guard Pilot."""

from __future__ import annotations

from ad_guard_pilot.guardrails.cedar import CedarDecision, CedarEvaluator, PolicyForbiddenError
from ad_guard_pilot.guardrails.crypto import (
    IdempotencyCache,
    canonical_plan_bytes,
    compute_plan_digest,
    sign_plan,
    verify_plan_signature,
)
from ad_guard_pilot.guardrails.engine import (
    GuardrailEngine,
    PlatformIdentity,
    enforce_worker_memory_ceiling,
    strip_and_inject_identity,
)
from ad_guard_pilot.guardrails.hitl import HITLStore, HITLTransitionResult
from ad_guard_pilot.guardrails.pii_vault import PIITokenVault
from ad_guard_pilot.guardrails.quarantine import QuarantineDecision, build_quarantine_plan
from ad_guard_pilot.guardrails.risk_scorer import (
    MICRO_REBALANCE_LIMIT_USD,
    ROLLING_24H_VELOCITY_CAP_USD,
    score_action_risk,
)
from ad_guard_pilot.guardrails.saga import (
    SagaCoordinator,
    SagaExecutionResult,
    SagaStep,
    verify_double_entry_balance,
)
from ad_guard_pilot.guardrails.tool_output import (
    ToolOutputInspectionResult,
    inspect_tool_output,
    redact_secrets_and_pii,
)

__all__ = [
    "CedarDecision",
    "CedarEvaluator",
    "GuardrailEngine",
    "HITLStore",
    "HITLTransitionResult",
    "IdempotencyCache",
    "MICRO_REBALANCE_LIMIT_USD",
    "PIITokenVault",
    "PlatformIdentity",
    "PolicyForbiddenError",
    "QuarantineDecision",
    "ROLLING_24H_VELOCITY_CAP_USD",
    "SagaCoordinator",
    "SagaExecutionResult",
    "SagaStep",
    "ToolOutputInspectionResult",
    "build_quarantine_plan",
    "canonical_plan_bytes",
    "compute_plan_digest",
    "enforce_worker_memory_ceiling",
    "inspect_tool_output",
    "redact_secrets_and_pii",
    "score_action_risk",
    "sign_plan",
    "strip_and_inject_identity",
    "verify_double_entry_balance",
    "verify_plan_signature",
]
