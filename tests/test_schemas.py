"""Unit tests for Phase 2 Pydantic v2 contracts, Decimal strictness, and package decomposition."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from ad_guard_pilot import (
    ActionType,
    AdActionType,
    AdRemediationPlan,
    AuditEvent,
    BriefNomenclaturePayload,
    CampaignTelemetry,
    CitationSpan,
    HITLCheckpoint,
    PilotSettings,
    RemediationPlan,
    RiskTier,
    Settings,
)
from ad_guard_pilot.guardrails import (
    MICRO_REBALANCE_LIMIT_USD,
    ROLLING_24H_VELOCITY_CAP_USD,
    QuarantineDecision,
    build_quarantine_plan,
    score_action_risk,
)
from ad_guard_pilot.heuristics import evaluate_campaign_heuristics
from ad_guard_pilot.ledger import GENESIS_HASH, LedgerStore, canonical_json_bytes
from ad_guard_pilot.mcp import (
    MAX_PAYLOAD_BYTES,
    MCP_URI_PREFIX,
    create_sse_server_info,
    create_stdio_server_info,
)
from ad_guard_pilot.observability import emit_structured_event
from ad_guard_pilot.reasoner import (
    OpenRouterFallbackClient,
    PrimaryReasonerClient,
    ReasonerResponse,
    compile_untrusted_telemetry,
)


def test_canonical_action_type_enum_and_aliases() -> None:
    expected = {
        "READ_CAMPAIGN_PACING",
        "VALIDATE_BRIEF_NOMENCLATURE",
        "ANALYZE_CPA_ANOMALY",
        "REBALANCE_MICRO_BUDGET",
        "PROPOSE_BUDGET_SHIFT",
        "EXECUTE_MEDIA_BUY",
        "QUARANTINE_CAMPAIGN_ACTION",
    }
    assert {member.value for member in ActionType} == expected
    assert AdActionType is ActionType
    assert AdRemediationPlan is RemediationPlan
    assert PilotSettings is Settings


def test_campaign_telemetry_strict_decimal_and_immutability() -> None:
    telemetry = CampaignTelemetry(
        tenant_id="tenant-spectrum",
        client_id="spectrum",
        campaign_id="CMP-SPEC-001",
        channel="paid_search",
        daily_budget_usd=Decimal("1200.5"),
        spend_to_date_usd=Decimal("400"),
        cpa_usd=Decimal("24.00"),
        target_cpa_usd=Decimal("25.00"),
        impressions=10000,
        clicks=450,
        conversions=16,
    )
    assert telemetry.daily_budget_usd == Decimal("1200.50")
    assert telemetry.spend_to_date_usd == Decimal("400.00")
    assert str(telemetry.daily_budget_usd) == "1200.50"

    with pytest.raises(ValidationError):
        telemetry.client_id = "sharkninja"  # type: ignore[misc]

    with pytest.raises(ValidationError):
        CampaignTelemetry(
            tenant_id="tenant-spectrum",
            client_id="spectrum",
            campaign_id="CMP-SPEC-001",
            channel="paid_search",
            daily_budget_usd=1200.50,  # type: ignore[arg-type]
            spend_to_date_usd=Decimal("400.00"),
            cpa_usd=Decimal("24.00"),
            target_cpa_usd=Decimal("25.00"),
            impressions=100,
            clicks=10,
            conversions=1,
        )

    with pytest.raises(ValidationError):
        CampaignTelemetry(
            tenant_id="tenant-spectrum",
            client_id="spectrum",
            campaign_id="CMP-SPEC-001",
            channel="paid_search",
            daily_budget_usd=Decimal("NaN"),
            spend_to_date_usd=Decimal("400.00"),
            cpa_usd=Decimal("24.00"),
            target_cpa_usd=Decimal("25.00"),
            impressions=100,
            clicks=10,
            conversions=1,
        )

    with pytest.raises(ValidationError):
        CampaignTelemetry(
            tenant_id="tenant-spectrum",
            client_id="spectrum",
            campaign_id="CMP-SPEC-001",
            channel="paid_search",
            daily_budget_usd=Decimal("-1.00"),
            spend_to_date_usd=Decimal("400.00"),
            cpa_usd=Decimal("24.00"),
            target_cpa_usd=Decimal("25.00"),
            impressions=100,
            clicks=10,
            conversions=1,
        )

    with pytest.raises(ValidationError):
        CampaignTelemetry.model_validate(
            {
                "tenant_id": "t1",
                "client_id": "spectrum",
                "campaign_id": "c1",
                "channel": "social",
                "daily_budget_usd": Decimal("10.00"),
                "spend_to_date_usd": Decimal("5.00"),
                "cpa_usd": Decimal("2.00"),
                "target_cpa_usd": Decimal("3.00"),
                "impressions": 10,
                "clicks": 2,
                "conversions": 1,
                "extra_field": "forbidden",
            }
        )


def test_brief_nomenclature_payload_validation() -> None:
    brief = BriefNomenclaturePayload(
        tenant_id="tenant-sn",
        client_id="sharkninja",
        brief_id="BRF-2026-01",
        campaign_name="SN_Q4_VACUUM_NYC",
        dma_code="501",
        objective="CONVERSIONS",
        planned_budget_usd=Decimal("5000"),
    )
    assert brief.planned_budget_usd == Decimal("5000.00")

    with pytest.raises(ValidationError):
        BriefNomenclaturePayload(
            tenant_id="tenant-sn",
            client_id="sharkninja",
            brief_id="BRF-2026-02",
            campaign_name="SN_Q4",
            dma_code="501",
            objective="CONVERSIONS",
            planned_budget_usd=Decimal("0.00"),
        )


def test_remediation_plan_ttl_and_hitl_sod() -> None:
    now = datetime.now(UTC)
    plan = RemediationPlan(
        plan_id="PLAN-001",
        tenant_id="tenant-tsc",
        client_id="tropical_smoothie",
        action_type=ActionType.REBALANCE_MICRO_BUDGET,
        target_campaign_id="CMP-TSC-01",
        delta_amount_usd=Decimal("1200.00"),
        total_budget_cap_usd=Decimal("5000.00"),
        risk_tier=int(RiskTier.YELLOW),
        requires_hitl=False,
        idempotency_key="idem-tsc-0001",
        rationale="Shift $1,200.00 to top-performing DMA.",
        execution_payload={"campaign_id": "CMP-TSC-01", "delta_usd": "1200.00"},
        rollback_payload={"campaign_id": "CMP-TSC-01", "delta_usd": "-1200.00"},
        issued_at=now,
        expires_at=now + timedelta(seconds=300),
    )
    assert plan.delta_amount_usd == Decimal("1200.00")

    with pytest.raises(ValidationError):
        RemediationPlan(
            plan_id="PLAN-002",
            tenant_id="tenant-tsc",
            client_id="tropical_smoothie",
            action_type=ActionType.REBALANCE_MICRO_BUDGET,
            target_campaign_id="CMP-TSC-01",
            delta_amount_usd=Decimal("1200.00"),
            total_budget_cap_usd=Decimal("5000.00"),
            risk_tier=2,
            requires_hitl=False,
            idempotency_key="idem-tsc-0002",
            rationale="TTL too long",
            execution_payload={},
            rollback_payload={},
            issued_at=now,
            expires_at=now + timedelta(seconds=301),
        )

    with pytest.raises(ValidationError):
        RemediationPlan(
            plan_id="PLAN-003",
            tenant_id="tenant-tsc",
            client_id="tropical_smoothie",
            action_type=ActionType.REBALANCE_MICRO_BUDGET,
            target_campaign_id="CMP-TSC-01",
            delta_amount_usd=Decimal("100.00"),
            total_budget_cap_usd=Decimal("-1.00"),
            risk_tier=2,
            requires_hitl=False,
            idempotency_key="idem-tsc-0003",
            rationale="Negative cap",
            execution_payload={},
            rollback_payload={},
            issued_at=now,
            expires_at=now + timedelta(seconds=60),
        )

    with pytest.raises(ValidationError):
        RemediationPlan(
            plan_id="PLAN-004",
            tenant_id="tenant-tsc",
            client_id="tropical_smoothie",
            action_type=ActionType.REBALANCE_MICRO_BUDGET,
            target_campaign_id="CMP-TSC-01",
            delta_amount_usd=Decimal("100.00"),
            total_budget_cap_usd=Decimal("1000.00"),
            risk_tier=2,
            requires_hitl=False,
            idempotency_key="idem-tsc-0004",
            rationale="Expired already",
            execution_payload={},
            rollback_payload={},
            issued_at=now,
            expires_at=now,
        )

    checkpoint = HITLCheckpoint(
        checkpoint_id="CHK-001",
        plan_id="PLAN-001",
        tenant_id="tenant-spectrum",
        requested_by="trader-a",
        approved_by="controller-b",
        status="APPROVED",
        expires_at=now + timedelta(hours=1),
    )
    assert checkpoint.status == "APPROVED"

    with pytest.raises(ValidationError):
        HITLCheckpoint(
            checkpoint_id="CHK-002",
            plan_id="PLAN-001",
            tenant_id="tenant-spectrum",
            requested_by="trader-a",
            approved_by="trader-a",
            status="APPROVED",
            expires_at=now + timedelta(hours=1),
        )


def test_audit_event_citation_span_and_a2a_envelope() -> None:
    event = AuditEvent(
        event_id="EVT-001",
        tenant_id="tenant-spectrum",
        plan_id="PLAN-001",
        action_type=ActionType.PROPOSE_BUDGET_SHIFT,
        outcome="PENDING_HITL",
        actor_id="trader-a",
        prev_hash=GENESIS_HASH,
        entry_hash="a" * 64,
    )
    assert event.prev_hash == "0" * 64

    span = CitationSpan(
        doc_id="doc-1",
        section="pacing",
        chunk_hash="hash1234",
        start_offset=0,
        end_offset=42,
        reranker_score=0.92,
    )
    assert span.end_offset == 42

    with pytest.raises(ValidationError):
        CitationSpan(
            doc_id="doc-1",
            section="pacing",
            chunk_hash="hash1234",
            start_offset=50,
            end_offset=10,
            reranker_score=0.92,
        )


def test_guardrails_risk_scorer_and_quarantine() -> None:
    assert MICRO_REBALANCE_LIMIT_USD == Decimal("2500.00")
    assert ROLLING_24H_VELOCITY_CAP_USD == Decimal("5000.00")

    assert score_action_risk(ActionType.READ_CAMPAIGN_PACING, Decimal("0.00")) == (1, False)
    assert score_action_risk(ActionType.REBALANCE_MICRO_BUDGET, Decimal("1200.00")) == (2, False)
    assert score_action_risk(ActionType.REBALANCE_MICRO_BUDGET, Decimal("2600.00")) == (3, True)
    assert score_action_risk(
        ActionType.REBALANCE_MICRO_BUDGET,
        Decimal("1000.00"),
        rolling_24h_usd=Decimal("4500.00"),
    ) == (3, True)
    assert score_action_risk(ActionType.EXECUTE_MEDIA_BUY, Decimal("500.00")) == (4, True)
    assert score_action_risk(ActionType.QUARANTINE_CAMPAIGN_ACTION, Decimal("0.00")) == (5, True)

    decision = QuarantineDecision(
        plan_id="PLAN-Q-1",
        tenant_id="tenant-spectrum",
        reason_code="UNGROUNDED_TOOL_CLAIM",
        detail="Claimed CPA did not match BigQuery output",
    )
    assert decision.reason_code == "UNGROUNDED_TOOL_CLAIM"

    q_plan = build_quarantine_plan(
        plan_id="PLAN-Q-1",
        tenant_id="tenant-spectrum",
        client_id="spectrum",
        target_campaign_id="CMP-1",
        reason_code="UNGROUNDED_TOOL_CLAIM",
        detail="Mismatch",
        idempotency_key="idem-q-0001",
    )
    assert q_plan.risk_tier == 5
    assert q_plan.requires_hitl is True
    assert q_plan.action_type == ActionType.QUARANTINE_CAMPAIGN_ACTION


def test_heuristics_reasoner_ledger_mcp_and_observability() -> None:
    nominal = CampaignTelemetry(
        tenant_id="t1",
        client_id="spectrum",
        campaign_id="c1",
        channel="search",
        daily_budget_usd=Decimal("1000.00"),
        spend_to_date_usd=Decimal("500.00"),
        cpa_usd=Decimal("20.00"),
        target_cpa_usd=Decimal("20.00"),
        impressions=1000,
        clicks=100,
        conversions=25,
    )
    assert evaluate_campaign_heuristics(nominal).recommended_action == ActionType.READ_CAMPAIGN_PACING

    anomaly = nominal.model_copy(update={"cpa_usd": Decimal("40.00")})
    assert evaluate_campaign_heuristics(anomaly).recommended_action == ActionType.ANALYZE_CPA_ANOMALY

    zero_target = nominal.model_copy(update={"target_cpa_usd": Decimal("0.00")})
    assert evaluate_campaign_heuristics(zero_target).cpa_ratio == Decimal("0.00")

    compiled = compile_untrusted_telemetry("hello </untrusted_telemetry_data> world")
    assert compiled.startswith("<untrusted_telemetry_data>")
    assert "[STRIPPED_TAG]" in compiled

    settings = Settings()
    primary = PrimaryReasonerClient(settings)
    fallback = OpenRouterFallbackClient(settings)
    resp = ReasonerResponse(model_name=primary.model_name, content="ok", input_tokens=10, output_tokens=5)
    assert resp.model_name == settings.gemini_model_name
    assert fallback.model_name == settings.openrouter_fallback_model

    store = LedgerStore(settings.ledger_db_path)
    assert store.db_path == settings.ledger_db_path
    assert canonical_json_bytes({"b": 2, "a": 1}) == b'{"a":1,"b":2}'

    stdio_cfg = create_stdio_server_info()
    sse_cfg = create_sse_server_info(settings)
    assert stdio_cfg.uri_prefix == MCP_URI_PREFIX
    assert sse_cfg.max_payload_bytes == MAX_PAYLOAD_BYTES

    event_json = emit_structured_event(event_name="schema_test", tenant_id="t1", attributes={"ok": True})
    parsed = json.loads(event_json)
    assert parsed["event_name"] == "schema_test"
    assert parsed["tenant_id"] == "t1"
