"""Phase 4 unit tests for GuardrailEngine, HMAC, HITL CAS, Cedar, Decimal sandbox, and Saga."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from ad_guard_pilot.guardrails.cedar import CedarEvaluator
from ad_guard_pilot.guardrails.crypto import compute_plan_digest, verify_plan_signature
from ad_guard_pilot.guardrails.engine import (
    GuardrailEngine,
    PlatformIdentity,
    enforce_worker_memory_ceiling,
    strip_and_inject_identity,
)
from ad_guard_pilot.guardrails.hitl import HITL_QUEUE_TTL_SEC, HITLStore
from ad_guard_pilot.guardrails.saga import SagaCoordinator, SagaStep, verify_double_entry_balance
from ad_guard_pilot.models.actions import ActionType, RiskTier


def test_guardrail_engine_quarantines_invalid_enum_and_missing_rollback() -> None:
    engine = GuardrailEngine(signing_secret="local-demo-secret-32-chars-minimum!")

    bad_enum = engine.build_and_seal_plan(
        plan_id="plan_001",
        tenant_id="spectrum",
        client_id="spectrum_biz",
        raw_action_type="DELETE_ALL_CAMPAIGNS",
        target_campaign_id="camp_1",
        delta_amount_usd=Decimal("100.00"),
        total_budget_cap_usd=Decimal("5000.00"),
        rationale="test",
        idempotency_key="idem_key_0001",
    )
    assert bad_enum.action_type == ActionType.QUARANTINE_CAMPAIGN_ACTION
    assert bad_enum.risk_tier == int(RiskTier.QUARANTINE)
    assert "INVALID_ACTION_ENUM_TYPE" in bad_enum.rationale

    missing_rb = engine.build_and_seal_plan(
        plan_id="plan_002",
        tenant_id="spectrum",
        client_id="spectrum_biz",
        raw_action_type="PROPOSE_BUDGET_SHIFT",
        target_campaign_id="camp_1",
        delta_amount_usd=Decimal("1000.00"),
        total_budget_cap_usd=Decimal("5000.00"),
        rationale="shift budget",
        idempotency_key="idem_key_0002",
        rollback_override={},
    )
    assert missing_rb.action_type == ActionType.QUARANTINE_CAMPAIGN_ACTION
    assert "MISSING_MANDATORY_ROLLBACK" in missing_rb.rationale


def test_guardrail_engine_hmac_signing_idempotency_and_dry_run() -> None:
    secret = "local-demo-secret-32-chars-minimum!"
    engine = GuardrailEngine(signing_secret=secret)

    plan = engine.build_and_seal_plan(
        plan_id="plan_003",
        tenant_id="tropical_smoothie",
        client_id="tsc_national",
        raw_action_type="REBALANCE_MICRO_BUDGET",
        target_campaign_id="camp_tsc_01",
        delta_amount_usd=Decimal("400.00"),
        total_budget_cap_usd=Decimal("4000.00"),
        rationale="Rebalance pacing",
        idempotency_key="idem_key_0003",
        dry_run=True,
    )
    assert plan.execution_payload["dry_run"] is True
    assert len(compute_plan_digest(plan)) == 64
    assert verify_plan_signature(plan, (secret,)) == (True, None)
    assert verify_plan_signature(plan, ("wrong-secret",)) == (False, "INVALID_SIGNATURE")

    expired_check = verify_plan_signature(plan, (secret,), now=datetime.now(UTC) + timedelta(seconds=301))
    assert expired_check == (False, "EXPIRED_PLAN")

    # Idempotency replay returns identical signed plan
    replayed = engine.build_and_seal_plan(
        plan_id="plan_999",
        tenant_id="tropical_smoothie",
        client_id="tsc_national",
        raw_action_type="REBALANCE_MICRO_BUDGET",
        target_campaign_id="camp_tsc_01",
        delta_amount_usd=Decimal("400.00"),
        total_budget_cap_usd=Decimal("4000.00"),
        rationale="Rebalance pacing",
        idempotency_key="idem_key_0003",
    )
    assert replayed.plan_id == "plan_003"
    assert replayed.signature == plan.signature


def test_platform_injected_identity_and_memory_ceiling() -> None:
    identity = PlatformIdentity(
        user_id="oidc-user-42",
        role="controller",
        entitled_tenant_ids=("spectrum",),
    )
    spoofed_args = {
        "user_id": "attacker",
        "role": "admin",
        "tenant_id": "sharkninja",
        "entitled_tenant_ids": ["sharkninja"],
        "campaign_id": "camp_1",
    }
    sanitized = strip_and_inject_identity(spoofed_args, identity)
    assert sanitized["user_id"] == "oidc-user-42"
    assert sanitized["role"] == "controller"
    assert sanitized["tenant_id"] == "spectrum"
    assert sanitized["entitled_tenant_ids"] == ["spectrum"]
    assert sanitized["campaign_id"] == "camp_1"

    ok_mem, rss_mb = enforce_worker_memory_ceiling(max_data_mb=2048, watchdog_mb=1750)
    assert isinstance(ok_mem, bool)
    assert rss_mb >= 0.0


async def test_hitl_store_cas_sod_and_two_stage_ttls(tmp_path: Path) -> None:
    store = HITLStore(tmp_path / "hitl.db", signing_secret="hitl-secret-key")
    store.create_checkpoint(
        checkpoint_id="chk_01",
        plan_id="plan_01",
        tenant_id="spectrum",
        requester_id="analyst_1",
        approval_token="tok_secret_123",
        token_ttl_sec=300,
        now_ms=1_000_000,
    )

    # Separation of duties blocks self-approval
    with pytest.raises(PermissionError, match="Separation of duties"):
        store.approve_and_resume(
            checkpoint_id="chk_01",
            plan_id="plan_01",
            reviewer_id="analyst_1",
            approval_token="tok_secret_123",
            now_ms=1_001_000,
        )

    # Valid approval via async wrapper
    res = await store.approve_and_resume_async(
        checkpoint_id="chk_01",
        plan_id="plan_01",
        reviewer_id="controller_1",
        approval_token="tok_secret_123",
        now_ms=1_001_000,
    )
    assert res.status == "APPROVED"

    # Replay CAS fails
    with pytest.raises(RuntimeError, match="HITL CAS failed"):
        store.approve_and_resume(
            checkpoint_id="chk_01",
            plan_id="plan_01",
            reviewer_id="controller_1",
            approval_token="tok_secret_123",
            now_ms=1_002_000,
        )

    # 24h queue expiry -> EXPIRED_VOIDED
    store.create_checkpoint(
        checkpoint_id="chk_02",
        plan_id="plan_02",
        tenant_id="spectrum",
        requester_id="analyst_1",
        approval_token="tok_secret_456",
        now_ms=1_000_000,
    )
    with pytest.raises(TimeoutError, match="EXPIRED_VOIDED"):
        store.approve_and_resume(
            checkpoint_id="chk_02",
            plan_id="plan_02",
            reviewer_id="controller_1",
            approval_token="tok_secret_456",
            now_ms=1_000_000 + (HITL_QUEUE_TTL_SEC * 1000) + 1,
        )

    # Rejection feedback loop escalates at 3 revisions
    store.create_checkpoint(
        checkpoint_id="chk_03",
        plan_id="plan_03",
        tenant_id="spectrum",
        requester_id="analyst_1",
        approval_token="tok_789",
        now_ms=1_000_000,
    )
    r1 = store.reject_with_feedback(checkpoint_id="chk_03", plan_id="plan_03", reviewer_id="c1", feedback="fix1")
    r2 = store.reject_with_feedback(checkpoint_id="chk_03", plan_id="plan_03", reviewer_id="c1", feedback="fix2")
    r3 = store.reject_with_feedback(checkpoint_id="chk_03", plan_id="plan_03", reviewer_id="c1", feedback="fix3")
    assert r1.status == "REJECTED_WITH_FEEDBACK"
    assert r2.status == "REJECTED_WITH_FEEDBACK"
    assert r3.status == "ESCALATED_MANUAL_REVIEW"


def test_cedar_policy_default_deny_and_forbid_wins() -> None:
    evaluator = CedarEvaluator(Path("policies/ad_guard.cedar"))

    # Cross-tenant forbid-wins
    deny_tenant = evaluator.evaluate(
        principal_role="admin",
        principal_tenants=("spectrum",),
        target_tenant_id="sharkninja",
        action_type=ActionType.READ_CAMPAIGN_PACING,
        risk_tier=1,
        hitl_approved=False,
    )
    assert deny_tenant.allowed is False
    assert deny_tenant.policy_id == "forbid-cross-tenant"

    # Risk >= 3 without HITL forbid-wins
    deny_hitl = evaluator.evaluate(
        principal_role="controller",
        principal_tenants=("spectrum",),
        target_tenant_id="spectrum",
        action_type=ActionType.PROPOSE_BUDGET_SHIFT,
        risk_tier=3,
        hitl_approved=False,
    )
    assert deny_hitl.allowed is False
    assert deny_hitl.policy_id == "forbid-unapproved-high-risk"

    # Controller with HITL + matching policy hash -> ALLOW
    allow_mut = evaluator.evaluate(
        principal_role="controller",
        principal_tenants=("spectrum",),
        target_tenant_id="spectrum",
        action_type=ActionType.PROPOSE_BUDGET_SHIFT,
        risk_tier=3,
        hitl_approved=True,
        expected_policy_hash=evaluator.policy_version_hash,
    )
    assert allow_mut.allowed is True

    # Default-deny for analyst on high-risk even with HITL flag
    deny_role = evaluator.evaluate(
        principal_role="analyst",
        principal_tenants=("spectrum",),
        target_tenant_id="spectrum",
        action_type=ActionType.EXECUTE_MEDIA_BUY,
        risk_tier=4,
        hitl_approved=True,
    )
    assert deny_role.allowed is False
    assert deny_role.policy_id == "default-deny"


def test_decimal_sandbox_and_lifo_saga_rollback(tmp_path: Path) -> None:
    balanced, variance = verify_double_entry_balance(
        [Decimal("125.50"), Decimal("74.50")],
        [Decimal("200.00")],
    )
    assert balanced is True
    assert variance == Decimal("0.00")

    with pytest.raises(TypeError, match="Strict Decimal"):
        verify_double_entry_balance([10.0], [Decimal("10.00")])  # type: ignore[list-item]

    coordinator = SagaCoordinator(tmp_path / "saga.db")
    calls: list[str] = []

    def _executor(tool_name: str, _args: dict[str, Any]) -> None:
        calls.append(tool_name)
        if tool_name == "step_3_fail":
            raise RuntimeError("boom")

    steps = [
        SagaStep(step_index=1, tool_name="step_1", args={}, compensator_tool="undo_1", compensator_args={}),
        SagaStep(step_index=2, tool_name="step_2", args={}, compensator_tool="undo_2", compensator_args={}),
        SagaStep(step_index=3, tool_name="step_3_fail", args={}, compensator_tool="undo_3", compensator_args={}),
    ]
    res = coordinator.execute_saga(saga_id="saga_01", steps=steps, executor=_executor)
    assert res.status == "ROLLED_BACK"
    assert res.executed_steps == [1, 2]
    assert res.compensated_steps == [2, 1]
    assert calls == ["step_1", "step_2", "step_3_fail", "undo_2", "undo_1"]

    # Dead-letter quarantine if compensator fails
    def _failing_comp_exec(tool_name: str, _args: dict[str, Any]) -> None:
        if tool_name == "step_2_fail":
            raise RuntimeError("forward fail")
        if tool_name == "undo_1_fail":
            raise RuntimeError("comp fail")

    dlq_steps = [
        SagaStep(step_index=1, tool_name="step_1", args={}, compensator_tool="undo_1_fail", compensator_args={}),
        SagaStep(step_index=2, tool_name="step_2_fail", args={}, compensator_tool="undo_2", compensator_args={}),
    ]
    dlq_res = coordinator.execute_saga(saga_id="saga_02", steps=dlq_steps, executor=_failing_comp_exec)
    assert dlq_res.status == "SAGA_DEAD_LETTER"
    assert dlq_res.quarantined is True
    assert dlq_res.quarantine_reason == "SAGA_COMPENSATION_FAILED"
