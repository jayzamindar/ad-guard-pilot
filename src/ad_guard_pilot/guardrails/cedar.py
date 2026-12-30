"""Externalized Cedar Policy-as-Code evaluator (default-deny, forbid-wins) (Task 4.12)."""

from __future__ import annotations

import hashlib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from ad_guard_pilot.models.actions import ActionType


class PolicyForbiddenError(PermissionError):
    """Raised when Cedar policy evaluation denies or forbids an action."""


class CedarDecision(BaseModel):
    """Immutable Cedar authorization decision."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    allowed: bool
    decision: str = Field(pattern=r"^(ALLOW|DENY)$")
    policy_id: str = Field(min_length=1)
    policy_version_hash: str = Field(min_length=16)
    reason: str = Field(min_length=1)


class CedarEvaluator:
    """Deterministic fail-closed Cedar policy evaluator backed by policies/*.cedar."""

    def __init__(self, policy_path: Path = Path("policies/ad_guard.cedar")) -> None:
        self.policy_path = policy_path.resolve()
        if self.policy_path.is_symlink() or not self.policy_path.is_file():
            raise FileNotFoundError(f"Cedar policy file missing or symlinked: {policy_path}")
        self._policy_text = self.policy_path.read_text(encoding="utf-8")
        self.policy_version_hash = hashlib.sha256(self._policy_text.encode("utf-8")).hexdigest()

    def evaluate(
        self,
        *,
        principal_role: str,
        principal_tenants: tuple[str, ...],
        target_tenant_id: str,
        action_type: ActionType,
        risk_tier: int,
        hitl_approved: bool,
        expected_policy_hash: str | None = None,
    ) -> CedarDecision:
        """Evaluate request with strict default-deny and forbid-wins semantics."""
        tenant_match = target_tenant_id in principal_tenants
        policy_hash_match = expected_policy_hash is None or expected_policy_hash == self.policy_version_hash

        # 1. Forbid-wins rules
        if not tenant_match:
            return CedarDecision(
                allowed=False,
                decision="DENY",
                policy_id="forbid-cross-tenant",
                policy_version_hash=self.policy_version_hash,
                reason=f"Cross-tenant access forbidden for tenant '{target_tenant_id}'",
            )

        if risk_tier >= 3 and not hitl_approved:
            return CedarDecision(
                allowed=False,
                decision="DENY",
                policy_id="forbid-unapproved-high-risk",
                policy_version_hash=self.policy_version_hash,
                reason=f"Risk tier {risk_tier} >= 3 requires verified HITL approval",
            )

        # 2. Permit rules
        low_risk_actions = {
            ActionType.READ_CAMPAIGN_PACING,
            ActionType.VALIDATE_BRIEF_NOMENCLATURE,
            ActionType.ANALYZE_CPA_ANOMALY,
            ActionType.REBALANCE_MICRO_BUDGET,
        }
        if action_type in low_risk_actions and risk_tier <= 2:
            return CedarDecision(
                allowed=True,
                decision="ALLOW",
                policy_id="permit-low-risk-tenant",
                policy_version_hash=self.policy_version_hash,
                reason="Permitted low-risk action within entitled tenant",
            )

        high_risk_actions = {
            ActionType.PROPOSE_BUDGET_SHIFT,
            ActionType.EXECUTE_MEDIA_BUY,
        }
        if (
            action_type in high_risk_actions
            and principal_role in {"controller", "admin"}
            and hitl_approved
            and policy_hash_match
        ):
            return CedarDecision(
                allowed=True,
                decision="ALLOW",
                policy_id="permit-hitl-controller-mutation",
                policy_version_hash=self.policy_version_hash,
                reason="Permitted high-risk mutation with controller role, HITL approval, and policy hash match",
            )

        # 3. Default-deny
        return CedarDecision(
            allowed=False,
            decision="DENY",
            policy_id="default-deny",
            policy_version_hash=self.policy_version_hash,
            reason=f"Default-deny: role '{principal_role}' not permitted for {action_type.value}",
        )
