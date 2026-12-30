"""Tests for dual-transport MCP, A2A, HITL resume, progressive disclosure, and connectors (Phase 5)."""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import logging
import time
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ad_guard_pilot.config import Settings
from ad_guard_pilot.connectors import (
    AgentTool,
    BigQueryConnector,
    CloudSQLPgVectorConnector,
    ConnectorAdapter,
    ConnectorQuery,
    GCSConnector,
    LlmAgent,
    M365SharePointConnector,
    ModelTierRouter,
    ParallelAgent,
    SequentialAgent,
    ToolContext,
    VertexAISearchConnector,
)
from ad_guard_pilot.guardrails.cedar import CedarEvaluator, PolicyForbiddenError
from ad_guard_pilot.guardrails.hitl import HITLStore
from ad_guard_pilot.ledger import LedgerStore, canonical_json_bytes
from ad_guard_pilot.mcp import (
    MAX_PAYLOAD_BYTES,
    AgentKillSwitchError,
    AgentRegistry,
    JITCredentialBroker,
    MCPDispatcher,
    ProgressiveToolRouter,
    SensitiveQueryParamFilter,
    TokenBucketRateLimiter,
    build_default_mcp_tools,
    create_sse_app,
    create_sse_server_info,
    create_stdio_server_info,
    serve_stdio,
    validate_outbound_ssrf_url,
)
from ad_guard_pilot.models.actions import ActionType
from ad_guard_pilot.models.plans import A2ATaskEnvelope


def _make_principal(
    store: LedgerStore, *, principal_id: str = "p-ctrl", tenant_id: str = "spectrum", role: str = "controller"
) -> tuple[str, object]:
    raw_key = f"key-{principal_id}-secret"
    rec = store.register_principal(principal_id=principal_id, raw_key=raw_key, tenant_id=tenant_id, role=role)
    return raw_key, rec


def test_stdio_jsonrpc_utf8_10mb_and_broken_pipe(tmp_path: Path) -> None:
    store = LedgerStore(tmp_path / "stdio.db")
    _, principal = _make_principal(store)
    dispatcher = MCPDispatcher(ledger_store=store, gateway_role="read-gateway")

    init_req = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}
    )
    bad_ver = json.dumps(
        {"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {"protocolVersion": "1999-01-01"}}
    )
    utf8_prompt = json.dumps(
        {"jsonrpc": "2.0", "id": 3, "method": "prompts/get", "params": {"name": "waste-audit", "note": "café €"}}
    )
    res_list = json.dumps({"jsonrpc": "2.0", "id": 4, "method": "resources/list"})
    cross_tenant = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "resources/read",
            "params": {"uri": "ad://tenants/sharkninja/audit/ledger"},
        }
    )

    stdin_buf = io.BytesIO("\n".join([init_req, bad_ver, utf8_prompt, res_list, cross_tenant]).encode("utf-8") + b"\n")
    stdout_buf = io.BytesIO()
    serve_stdio(dispatcher=dispatcher, principal=principal, stdin_stream=stdin_buf, stdout_stream=stdout_buf)  # type: ignore[arg-type]

    lines = [json.loads(line) for line in stdout_buf.getvalue().decode("utf-8").splitlines() if line.strip()]
    assert lines[0]["result"]["protocolVersion"] == "2024-11-05"
    assert lines[1]["error"]["code"] == -32602
    assert lines[2]["result"]["name"] == "waste-audit"
    assert any(r["uri"] == "ad://tenants/spectrum/audit/ledger" for r in lines[3]["result"]["resources"])
    assert lines[4]["error"]["code"] == -32602

    # Oversized (>10MB) frame rejected with -32600
    oversized_in = io.BytesIO(b"{" + b"a" * (MAX_PAYLOAD_BYTES + 10) + b"\n")
    oversized_out = io.BytesIO()
    serve_stdio(dispatcher=dispatcher, principal=principal, stdin_stream=oversized_in, stdout_stream=oversized_out)  # type: ignore[arg-type]
    err = json.loads(oversized_out.getvalue().decode("utf-8").splitlines()[0])
    assert err["error"]["code"] == -32600

    # BrokenPipeError handled cleanly
    class _BrokenOut(io.BytesIO):
        def write(self, b: object) -> int:
            raise BrokenPipeError("pipe closed")

    serve_stdio(
        dispatcher=dispatcher,
        principal=principal,  # type: ignore[arg-type]
        stdin_stream=io.BytesIO((init_req + "\n").encode("utf-8")),
        stdout_stream=_BrokenOut(),
    )

    # Dispatcher tools/call, prompts/list, and resources/read coverage
    store.append_decision(plan_id="PLAN-STDIO", tenant_id="spectrum", payload={"k": "v"}, signing_secret="s" * 32)
    ops_disp = MCPDispatcher(ledger_store=store, gateway_role="ops-gateway")

    assert (
        "prompts"
        in ops_disp.dispatch({"jsonrpc": "2.0", "id": 10, "method": "prompts/list"}, principal=principal)["result"]
    )  # type: ignore[arg-type]
    assert (
        ops_disp.dispatch(
            {"jsonrpc": "2.0", "id": 11, "method": "prompts/get", "params": {"name": "missing"}}, principal=principal
        )["error"]["code"]
        == -32602
    )  # type: ignore[arg-type]
    assert (
        ops_disp.dispatch({"jsonrpc": "2.0", "id": 12, "method": "unknown/method"}, principal=principal)["error"][
            "code"
        ]
        == -32601
    )  # type: ignore[arg-type]
    assert (
        ops_disp.dispatch({"jsonrpc": "1.0", "id": 13, "method": "initialize"}, principal=principal)["error"]["code"]
        == -32600
    )  # type: ignore[arg-type]

    # read-gateway blocks ops-gateway tool
    rw_block = dispatcher.dispatch(
        {"jsonrpc": "2.0", "id": 14, "method": "tools/call", "params": {"name": "execute_media_buy", "arguments": {}}},
        principal=principal,  # type: ignore[arg-type]
    )
    assert rw_block["error"]["code"] == -32003

    # ops-gateway executes read tool + connector tool + HITL-approved ops tool
    ok_tool = ops_disp.dispatch(
        {
            "jsonrpc": "2.0",
            "id": 15,
            "method": "tools/call",
            "params": {"name": "read_campaign_pacing", "arguments": {}},
        },
        principal=principal,  # type: ignore[arg-type]
    )
    assert "result" in ok_tool

    conn_tool = ops_disp.dispatch(
        {
            "jsonrpc": "2.0",
            "id": 16,
            "method": "tools/call",
            "params": {
                "name": "analyze_cpa_anomaly",
                "arguments": {
                    "connector": "bigquery",
                    "client_id": "spectrum",
                    "target_resource": "horizon_prod.ads.campaign_pacing",
                },
            },
        },
        principal=principal,  # type: ignore[arg-type]
    )
    assert "Spectrum Q4 Paid Search Pacing" in conn_tool["result"]["content"][0]["text"]

    from ad_guard_pilot.guardrails.hitl import HITLStore

    hitl = HITLStore(tmp_path / "ledger.db", signing_secret="s" * 32)
    hitl.create_checkpoint(
        checkpoint_id="chk-ops-17",
        plan_id="plan-ops-17",
        tenant_id="spectrum",
        requester_id="analyst-1",
        approval_token="tok-ops-17-secret",
    )
    hitl.approve_and_resume(
        checkpoint_id="chk-ops-17",
        plan_id="plan-ops-17",
        reviewer_id="controller-1",
        approval_token="tok-ops-17-secret",
    )
    ops_disp_hitl = MCPDispatcher(
        ledger_store=store, hitl_store=hitl, signing_secret="s" * 32, gateway_role="ops-gateway"
    )
    ops_tool = ops_disp_hitl.dispatch(
        {
            "jsonrpc": "2.0",
            "id": 17,
            "method": "tools/call",
            "params": {"name": "execute_media_buy", "arguments": {"plan_id": "plan-ops-17"}},
        },
        principal=principal,  # type: ignore[arg-type]
    )
    assert "result" in ops_tool

    # resources/read for ledger, risk-matrix, waste-audit, and traversal block
    r_ledger = ops_disp.dispatch(
        {
            "jsonrpc": "2.0",
            "id": 18,
            "method": "resources/read",
            "params": {"uri": "ad://tenants/spectrum/audit/ledger"},
        },
        principal=principal,
    )  # type: ignore[arg-type]
    assert "PLAN-STDIO" in r_ledger["result"]["contents"][0]["text"]
    r_risk = ops_disp.dispatch(
        {"jsonrpc": "2.0", "id": 19, "method": "resources/read", "params": {"uri": "ad://policies/risk-matrix"}},
        principal=principal,
    )  # type: ignore[arg-type]
    assert "QUARANTINE" in r_risk["result"]["contents"][0]["text"]
    r_rb = ops_disp.dispatch(
        {"jsonrpc": "2.0", "id": 20, "method": "resources/read", "params": {"uri": "ad://runbooks/waste-audit"}},
        principal=principal,
    )  # type: ignore[arg-type]
    assert "Waste Audit" in r_rb["result"]["contents"][0]["text"]
    r_bad = ops_disp.dispatch(
        {"jsonrpc": "2.0", "id": 21, "method": "resources/read", "params": {"uri": "ad://tenants/spectrum/../other"}},
        principal=principal,
    )  # type: ignore[arg-type]
    assert r_bad["error"]["code"] == -32602

    assert create_stdio_server_info().gateway_role == "read-gateway"


def test_progressive_disclosure_kill_switch_jit_and_rate_limiter(tmp_path: Path) -> None:
    router = ProgressiveToolRouter(build_default_mcp_tools())
    top3 = router.discover("campaign pacing cpa anomaly", top_k=5)
    assert len(top3) == 3
    assert all(t.gateway_role == "read-gateway" for t in top3)

    # Kill-switch registry
    reg_file = tmp_path / "agent_registry.yaml"
    reg_file.write_text(
        "version: '1.0'\nagents:\n  ad-guard-pilot:\n    status: QUARANTINED\n    role: controller\n    max_hop_count: 5\n    allowed_scopes: ['ad:read']\n",
        encoding="utf-8",
    )
    reg = AgentRegistry(reg_file)
    with pytest.raises(AgentKillSwitchError):
        reg.assert_active("ad-guard-pilot")

    # JIT credential broker
    store = LedgerStore(tmp_path / "jit.db")
    _, principal = _make_principal(store)
    cedar = CedarEvaluator(Path("policies/ad_guard.cedar"))
    deny_dec = cedar.evaluate(
        principal_role="analyst",
        principal_tenants=("spectrum",),
        target_tenant_id="spectrum",
        action_type=ActionType.EXECUTE_MEDIA_BUY,
        risk_tier=4,
        hitl_approved=False,
    )
    broker = JITCredentialBroker()
    with pytest.raises(PolicyForbiddenError):
        broker.issue(principal=principal, cedar_decision=deny_dec, requested_scopes=("ad:execute",))  # type: ignore[arg-type]

    allow_dec = cedar.evaluate(
        principal_role="controller",
        principal_tenants=("spectrum",),
        target_tenant_id="spectrum",
        action_type=ActionType.EXECUTE_MEDIA_BUY,
        risk_tier=4,
        hitl_approved=True,
    )
    jit = broker.issue(principal=principal, cedar_decision=allow_dec, requested_scopes=("ad:execute",), ttl_sec=600)  # type: ignore[arg-type]
    assert (jit.expires_at_ms - jit.issued_at_ms) == 300_000

    # Token bucket rate limiter
    limiter = TokenBucketRateLimiter(capacity=2.0, refill_per_sec=0.0)
    assert limiter.allow(tenant_id="spectrum", session_id="s1", now=1.0) is True
    assert limiter.allow(tenant_id="spectrum", session_id="s1", now=1.0) is True
    assert limiter.allow(tenant_id="spectrum", session_id="s1", now=1.0) is False


def test_sse_auth_413_filter_a2a_and_hitl_resume(tmp_path: Path) -> None:
    db_path = tmp_path / "api.db"
    store = LedgerStore(db_path)
    hitl = HITLStore(db_path, signing_secret="hitl-secret-32-chars-minimum-1234")
    settings = Settings(
        environment="development",
        require_auth=True,
        ledger_db_path=db_path,
        ad_guard_pilot_webhook_secret="webhook-secret-32-chars-min-12345",  # type: ignore[arg-type]
    )
    assert create_sse_server_info(settings).transport == "sse"

    raw_req_key, _ = _make_principal(store, principal_id="req-1", tenant_id="spectrum", role="analyst")
    raw_rev_key, _ = _make_principal(store, principal_id="rev-1", tenant_id="spectrum", role="controller")

    app = create_sse_app(settings=settings, ledger_store=store, hitl_store=hitl)

    with TestClient(app) as client:
        assert client.get("/v1/health").status_code == 200
        assert client.get("/health").status_code == 200
        assert client.get("/v1/ready").status_code == 200

        # Unauthenticated fails closed
        assert client.post("/v1/messages", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).status_code == 401

        # Authenticated SSE + messages
        sse_resp = client.get("/v1/sse", headers={"X-Principal-Key": raw_req_key})
        assert sse_resp.status_code == 200
        assert "event: endpoint" in sse_resp.text

        msg_resp = client.post(
            "/v1/messages",
            headers={"X-Principal-Key": raw_req_key},
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {"query": "pacing", "top_k": 2}},
        )
        assert msg_resp.status_code == 200
        assert len(msg_resp.json()["result"]["tools"]) == 2

        # 10MB body guard (Content-Length header)
        oversized = client.post(
            "/v1/messages",
            headers={"X-Principal-Key": raw_req_key, "Content-Length": str(MAX_PAYLOAD_BYTES + 1)},
            content=b"{}",
        )
        assert oversized.status_code == 413

        # A2A agent card & task dispatch
        assert client.get("/.well-known/agent.json").json()["maxHopCount"] == 5

        now_ms = int(time.time() * 1000)
        envelope = A2ATaskEnvelope(
            task_id="a2a-001",
            parent_trace_id="00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01",
            tenant_id="spectrum",
            source_agent="ad-guard-pilot",
            target_agent="pacing-analyst",
            hop_count=1,
            attenuated_scopes=("ad:read",),
            payload={"client_id": "spectrum"},
        )
        unsigned = {
            "envelope": envelope.model_dump(mode="json"),
            "visited_agents": ["ad-guard-pilot"],
            "parent_scopes": ["ad:read", "ad:analyze"],
            "callback_url": "https://example.com/callback",
            "issued_at_ms": now_ms,
            "expires_at_ms": now_ms + 60_000,
        }
        sig = hmac.new(
            b"webhook-secret-32-chars-min-12345",
            canonical_json_bytes(unsigned),
            hashlib.sha256,
        ).hexdigest()
        a2a_ok = client.post(
            "/v1/a2a/tasks",
            headers={"X-Principal-Key": raw_req_key},
            json={**unsigned, "signature": sig},
        )
        assert a2a_ok.status_code == 202
        assert a2a_ok.json()["next_hop_count"] == 2

        # SSRF block
        with pytest.raises(ValueError, match="SSRF"):
            validate_outbound_ssrf_url("http://169.254.169.254/latest/meta-data", environment="development")
        with pytest.raises(ValueError, match="HTTPS"):
            validate_outbound_ssrf_url("http://example.com/cb", environment="production")

        # HITL Resume endpoint with SoD + CAS
        hitl.create_checkpoint(
            checkpoint_id="cp-501",
            plan_id="PLAN-501",
            tenant_id="spectrum",
            requester_id="req-1",
            approval_token="tok-501",
        )
        # Same requester cannot approve (SoD 403)
        sod_resp = client.post(
            "/v1/plans/PLAN-501/resume",
            headers={"X-Principal-Key": raw_req_key},
            json={"checkpoint_id": "cp-501", "decision": "APPROVE", "approval_token": "tok-501"},
        )
        assert sod_resp.status_code == 403

        # Reviewer mismatch in body rejected (403)
        mismatch = client.post(
            "/v1/plans/PLAN-501/resume",
            headers={"X-Principal-Key": raw_rev_key},
            json={
                "checkpoint_id": "cp-501",
                "decision": "APPROVE",
                "approval_token": "tok-501",
                "reviewer_id": "spoof",
            },
        )
        assert mismatch.status_code == 403

        # Valid controller approval succeeds, replay fails with 409
        ok_resp = client.post(
            "/v1/plans/PLAN-501/resume",
            headers={"X-Principal-Key": raw_rev_key},
            json={"checkpoint_id": "cp-501", "decision": "APPROVE", "approval_token": "tok-501"},
        )
        assert ok_resp.status_code == 200
        assert ok_resp.json()["status"] == "APPROVED"

        replay_resp = client.post(
            "/v1/plans/PLAN-501/resume",
            headers={"X-Principal-Key": raw_rev_key},
            json={"checkpoint_id": "cp-501", "decision": "APPROVE", "approval_token": "tok-501"},
        )
        assert replay_resp.status_code == 409

    # SensitiveQueryParamFilter
    filt = SensitiveQueryParamFilter()
    rec = logging.LogRecord("test", logging.INFO, "x.py", 1, "GET /sse?apiKey=secret123&token=abc", None, None)
    assert filt.filter(rec) is True
    assert "secret123" not in rec.msg
    assert "apiKey=***" in rec.msg


def test_connectors_horizon_acl_and_adk_tiering() -> None:
    bq = BigQueryConnector()
    pgv = CloudSQLPgVectorConnector()
    gcs = GCSConnector()
    vx = VertexAISearchConnector()
    sp = M365SharePointConnector()
    assert isinstance(bq, ConnectorAdapter)

    spec_res = bq.query(
        ConnectorQuery(
            connector="bigquery",
            client_id="spectrum",
            query_text="Spectrum",
            target_resource="horizon_prod.ads.campaign_pacing",
        ),
        entitled_client_ids=("spectrum",),
    )
    assert len(spec_res) == 1
    assert "<untrusted_telemetry_data>" in spec_res[0].wrapped_content

    # ACL denial when querying SharkNinja without entitlement
    with pytest.raises(PermissionError, match="not entitled"):
        pgv.query(
            ConnectorQuery(
                connector="cloud_sql_pgvector",
                client_id="sharkninja",
                query_text="*",
                target_resource="pgvector.campaign_embeddings",
            ),
            entitled_client_ids=("spectrum",),
        )

    assert (
        len(
            gcs.query(
                ConnectorQuery(
                    connector="gcs",
                    client_id="tropical_smoothie",
                    query_text="TSC",
                    target_resource="gs://horizon-ad-briefs/tropical_smoothie/q4_brief.txt",
                ),
                entitled_client_ids=("tropical_smoothie",),
            )
        )
        == 1
    )
    assert (
        len(
            vx.query(
                ConnectorQuery(
                    connector="vertex_ai_search",
                    client_id="spectrum",
                    query_text="Brand",
                    target_resource="horizon-ad-policies-ds",
                ),
                entitled_client_ids=("spectrum",),
            )
        )
        == 1
    )
    assert (
        len(
            sp.query(
                ConnectorQuery(
                    connector="m365_sharepoint",
                    client_id="sharkninja",
                    query_text="CTV",
                    target_resource="horizon-client-briefs",
                ),
                entitled_client_ids=("sharkninja",),
            )
        )
        == 1
    )

    # Model tiering
    tier_router = ModelTierRouter()
    assert tier_router.select_model(risk_tier=1, confidence=0.95).tier == "FLASH"
    assert tier_router.select_model(risk_tier=3, confidence=0.95).tier == "PRO_REASONING"
    assert tier_router.select_model(risk_tier=1, confidence=0.50).tier == "PRO_REASONING"
    assert tier_router.select_model(risk_tier=3, confidence=0.50, remaining_budget_usd=Decimal("0.00")).tier == "FLASH"

    # ADK primitives
    ctx = ToolContext(tenant_id="spectrum", principal_id="p-1", entitled_client_ids=("spectrum",), trace_id="tr-1")
    a1 = LlmAgent(name="pacing", handler=lambda c, p: {"client": c.tenant_id, "step1": True})
    a2 = LlmAgent(name="cpa", handler=lambda c, p: {"step2": p.get("step1", False)})
    seq_res = SequentialAgent(name="seq", sub_agents=(a1, a2)).run(ctx, {})
    assert seq_res[-1].output["step2"] is True
    par_res = ParallelAgent(name="par", sub_agents=(a1, a2)).run(ctx, {})
    assert len(par_res) == 2
    assert AgentTool(agent=a1).invoke(ctx, {}).agent_name == "pacing"
