"""Authenticated SSE HTTP MCP transport, A2A interoperability, and HITL resume (Tasks 5.2-5.4, 5.9-5.13)."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import ipaddress
import json
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ad_guard_pilot import __version__
from ad_guard_pilot.config import Settings
from ad_guard_pilot.guardrails.engine import GuardrailEngine
from ad_guard_pilot.guardrails.hitl import HITLStore
from ad_guard_pilot.guardrails.risk_scorer import ROLLING_24H_VELOCITY_CAP_USD
from ad_guard_pilot.ledger.store import LedgerStore, PrincipalRecord, canonical_json_bytes
from ad_guard_pilot.mcp.server_stdio import MAX_PAYLOAD_BYTES, MCP_URI_PREFIX, MCPDispatcher, MCPServerConfig
from ad_guard_pilot.mcp.tool_registry import AgentKillSwitchError, AgentRegistry
from ad_guard_pilot.models.actions import ActionType
from ad_guard_pilot.models.plans import MAX_A2A_HOP_COUNT, A2ATaskEnvelope
from ad_guard_pilot.models.telemetry import StrictDecimal
from ad_guard_pilot.reasoner.callbacks import after_model_callback

_SENSITIVE_QUERY_RE = re.compile(
    r"([?&](?:api[_-]?key|token|secret|principal[_-]?key)=)([^&\s]+)",
    re.IGNORECASE,
)


class SensitiveQueryParamFilter(logging.Filter):
    """Access-log filter masking sensitive query parameters (?apiKey=***)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _SENSITIVE_QUERY_RE.sub(r"\1***", record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    _SENSITIVE_QUERY_RE.sub(r"\1***", arg) if isinstance(arg, str) else arg for arg in record.args
                )
        return True


class EvaluateRequest(BaseModel):
    """Payload for POST /v1/evaluate and POST /evaluate."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    request_id: str = Field(min_length=1, max_length=128)
    client_id: str | None = Field(default=None, min_length=1, max_length=64)
    action_type: str = Field(default="PROPOSE_BUDGET_SHIFT", min_length=1, max_length=64)
    campaign_id: str = Field(default="SPEC_Q1_FIBER_DMA501", min_length=1, max_length=128)
    delta_amount_usd: StrictDecimal = Field(default=Decimal("0.00"))
    total_budget_cap_usd: StrictDecimal = Field(default=Decimal("50000.00"))
    rationale: str = Field(default="Evaluate campaign action", min_length=1, max_length=2000)
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=128)
    model_response_text: str | None = Field(default=None, max_length=4000)
    checkpoint_id: str | None = Field(default=None, min_length=1, max_length=128)
    approval_token: str | None = Field(default=None, min_length=8, max_length=128)


class HITLResumeRequest(BaseModel):
    """Payload for POST /v1/plans/{plan_id}/resume."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    checkpoint_id: str = Field(min_length=1, max_length=128)
    decision: str = Field(pattern=r"^(APPROVE|REJECT)$")
    approval_token: str | None = None
    reviewer_id: str | None = None
    feedback: str | None = Field(default=None, max_length=1000)


class A2ATaskRequest(BaseModel):
    """Authenticated A2A task dispatch payload with HMAC sealing and SSRF callback check."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    envelope: A2ATaskEnvelope
    visited_agents: tuple[str, ...] = ()
    parent_scopes: tuple[str, ...] = ()
    callback_url: str | None = None
    issued_at_ms: int
    expires_at_ms: int
    signature: str = Field(min_length=16)


def create_sse_server_info(settings: Settings, *, gateway_role: str = "ops-gateway") -> MCPServerConfig:
    """Return SSE MCP server configuration bound to runtime settings."""
    _ = settings.sse_drain_timeout_sec
    return MCPServerConfig(
        transport="sse",
        uri_prefix=MCP_URI_PREFIX,
        max_payload_bytes=MAX_PAYLOAD_BYTES,
        gateway_role=gateway_role,
    )


def validate_outbound_ssrf_url(url: str, *, environment: str) -> None:
    """Block RFC 1918, loopback, link-local metadata (169.254.169.254), and non-HTTPS in production."""
    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    if environment == "production" and scheme != "https":
        raise ValueError("Non-HTTPS callback URL forbidden in production")
    if scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Invalid callback URL scheme or host")

    host = parsed.hostname.lower()
    if host in {"localhost", "metadata.google.internal"}:
        raise ValueError(f"SSRF blocked host: {host}")

    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return

    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
        raise ValueError(f"SSRF blocked IP address: {ip}")


async def _read_bounded_body(request: Request, max_bytes: int = MAX_PAYLOAD_BYTES) -> bytes:
    """Dual-layer 10MB body guard (Content-Length + streaming byte counter)."""
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > max_bytes:
                raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail="Payload exceeds 10MB")
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Content-Length") from exc

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail="Payload exceeds 10MB")
        chunks.append(chunk)
    return b"".join(chunks)


def create_sse_app(
    *,
    settings: Settings,
    ledger_store: LedgerStore,
    hitl_store: HITLStore | None = None,
    dispatcher: MCPDispatcher | None = None,
    agent_registry: AgentRegistry | None = None,
) -> FastAPI:
    """Build authenticated FastAPI SSE/A2A/HITL application with bounded shutdown drainage."""
    active_streams: set[asyncio.Event] = set()
    signing_secret = (
        settings.plan_signing_secret.get_secret_value()
        if settings.plan_signing_secret is not None
        else "dev-ephemeral-signing-secret-32-chars"
    )
    guardrail_engine = GuardrailEngine(signing_secret=signing_secret)
    resolved_dispatcher = dispatcher or MCPDispatcher(
        ledger_store=ledger_store,
        hitl_store=hitl_store,
        guardrail_engine=guardrail_engine,
        signing_secret=signing_secret,
        agent_registry=agent_registry,
        gateway_role="ops-gateway",
    )

    @asynccontextmanager
    async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            for stop_event in list(active_streams):
                stop_event.set()
            if active_streams:
                await asyncio.sleep(min(0.05, float(settings.sse_drain_timeout_sec)))
            await ledger_store.checkpoint_wal_async("TRUNCATE")

    app = FastAPI(title="Ad Guard Pilot MCP/A2A Gateway", version=__version__, lifespan=_lifespan)
    access_logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(flt, SensitiveQueryParamFilter) for flt in access_logger.filters):
        access_logger.addFilter(SensitiveQueryParamFilter())

    def _authenticate(request: Request) -> PrincipalRecord:
        principal_key = request.headers.get("x-principal-key")
        if principal_key:
            principal = ledger_store.authenticate_principal(principal_key)
            if principal is None:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired principal key")
            return principal

        auth_header = request.headers.get("authorization", "")
        bearer_token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
        presented = bearer_token or request.headers.get("x-api-key", "") or request.query_params.get("apiKey", "")

        if settings.allow_shared_mcp_key_fallback and settings.mcp_api_key is not None:
            expected = settings.mcp_api_key.get_secret_value()
            if presented and hmac.compare_digest(presented, expected):
                return PrincipalRecord(
                    principal_id="shared-mcp-service",
                    tenant_id="default",
                    role="admin",
                    is_active=True,
                    expires_at_ms=None,
                    created_at_ms=int(time.time() * 1000),
                )

        if not settings.require_auth and settings.environment != "production":
            return PrincipalRecord(
                principal_id="dev-local",
                tenant_id="default",
                role="controller",
                is_active=True,
                expires_at_ms=None,
                created_at_ms=int(time.time() * 1000),
            )

        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    @app.get("/v1/health")
    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "ad-guard-pilot"}

    @app.get("/v1/ready")
    @app.get("/ready")
    async def ready() -> dict[str, str]:
        return {"status": "ready", "environment": settings.environment}

    @app.get("/v1/sse")
    @app.get("/sse")
    async def sse_endpoint(request: Request) -> StreamingResponse:
        principal = _authenticate(request)
        stop_event = asyncio.Event()
        active_streams.add(stop_event)

        async def _event_stream() -> AsyncIterator[str]:
            try:
                yield f"event: endpoint\ndata: /v1/messages?tenant={principal.tenant_id}\n\n"
                deadline = time.monotonic() + float(settings.sse_drain_timeout_sec)
                while not stop_event.is_set() and time.monotonic() < deadline:
                    if await request.is_disconnected():
                        break
                    with contextlib.suppress(TimeoutError):
                        await asyncio.wait_for(stop_event.wait(), timeout=0.05)
                    break
            finally:
                active_streams.discard(stop_event)

        return StreamingResponse(_event_stream(), media_type="text/event-stream")

    @app.post("/v1/messages")
    @app.post("/messages")
    async def messages_endpoint(request: Request) -> JSONResponse:
        principal = _authenticate(request)
        raw_body = await _read_bounded_body(request, MAX_PAYLOAD_BYTES)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}},
            )
        session_id = request.headers.get("x-session-id", "sse-default")
        result = await asyncio.to_thread(
            resolved_dispatcher.dispatch,
            payload,
            principal=principal,
            session_id=session_id,
        )
        return JSONResponse(status_code=status.HTTP_200_OK, content=result)

    @app.post("/v1/evaluate")
    @app.post("/evaluate")
    async def evaluate_endpoint(request: Request) -> JSONResponse:
        principal = _authenticate(request)
        raw_body = await _read_bounded_body(request, MAX_PAYLOAD_BYTES)
        try:
            body = EvaluateRequest.model_validate_json(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, ValidationError) as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

        if body.client_id is not None and body.client_id != principal.tenant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Cross-tenant access forbidden for client_id '{body.client_id}'",
            )

        plan_id = f"plan-{body.request_id}"
        idem_key = body.idempotency_key or f"idem-{body.request_id}-{uuid.uuid4().hex[:8]}"
        rolling_24h = await asyncio.to_thread(
            ledger_store.sum_24h_campaign_delta,
            tenant_id=principal.tenant_id,
            client_id=principal.tenant_id,
            campaign_id=body.campaign_id,
        )
        sealed_plan = guardrail_engine.build_and_seal_plan(
            plan_id=plan_id,
            tenant_id=principal.tenant_id,
            client_id=principal.tenant_id,
            raw_action_type=body.action_type,
            target_campaign_id=body.campaign_id,
            delta_amount_usd=body.delta_amount_usd,
            total_budget_cap_usd=body.total_budget_cap_usd,
            rationale=body.rationale,
            idempotency_key=idem_key,
            rolling_24h_usd=rolling_24h,
        )
        if body.model_response_text is not None:
            grounding = after_model_callback(
                body.model_response_text,
                [sealed_plan.model_dump(mode="json")],
            )
            if not grounding.allowed:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"{grounding.reason_code}: {grounding.detail}",
                )

        is_quarantined = sealed_plan.action_type == ActionType.QUARANTINE_CAMPAIGN_ACTION
        checkpoint_id: str | None = None
        if sealed_plan.requires_hitl and not is_quarantined and hitl_store is not None:
            checkpoint_id = body.checkpoint_id or f"chk-{body.request_id}"
            tok = body.approval_token or f"tok-{uuid.uuid4().hex[:16]}"
            await asyncio.to_thread(
                hitl_store.create_checkpoint,
                checkpoint_id=checkpoint_id,
                plan_id=sealed_plan.plan_id,
                tenant_id=principal.tenant_id,
                requester_id=principal.principal_id,
                approval_token=tok,
            )

        plan_payload = sealed_plan.model_dump(mode="json")
        if (
            sealed_plan.action_type
            in {
                ActionType.REBALANCE_MICRO_BUDGET,
                ActionType.PROPOSE_BUDGET_SHIFT,
                ActionType.EXECUTE_MEDIA_BUY,
            }
            and not sealed_plan.requires_hitl
            and not is_quarantined
        ):
            allowed_vel, prior_24h, entry = await asyncio.to_thread(
                ledger_store.append_budget_decision_atomic,
                plan_id=sealed_plan.plan_id,
                tenant_id=principal.tenant_id,
                client_id=principal.tenant_id,
                campaign_id=body.campaign_id,
                delta_amount_usd=body.delta_amount_usd,
                velocity_cap_usd=ROLLING_24H_VELOCITY_CAP_USD,
                payload=plan_payload,
                signing_secret=signing_secret,
            )
            if not allowed_vel or entry is None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Rolling 24h velocity cap exceeded (prior ${prior_24h})",
                )
        else:
            entry = await ledger_store.append_decision_async(
                plan_id=sealed_plan.plan_id,
                tenant_id=principal.tenant_id,
                payload=plan_payload,
                signing_secret=signing_secret,
            )

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "plan_id": sealed_plan.plan_id,
                "action_type": sealed_plan.action_type.value,
                "risk_score": sealed_plan.risk_tier,
                "requires_hitl": sealed_plan.requires_hitl,
                "quarantined": is_quarantined,
                "checkpoint_id": checkpoint_id,
                "ledger_seq": entry.seq,
                "expires_at": sealed_plan.expires_at.isoformat(),
                "plan_signature": sealed_plan.signature,
            },
        )

    @app.get("/.well-known/agent.json")
    async def agent_card() -> dict[str, Any]:
        return {
            "name": "ad-guard-pilot",
            "version": __version__,
            "protocol": "a2a/1.0",
            "mcpProtocolVersion": "2024-11-05",
            "uriPrefix": MCP_URI_PREFIX,
            "maxHopCount": MAX_A2A_HOP_COUNT,
            "capabilities": ["read_campaign_pacing", "validate_brief_nomenclature", "analyze_cpa_anomaly"],
        }

    @app.post("/v1/a2a/tasks")
    async def a2a_tasks(request: Request) -> JSONResponse:
        principal = _authenticate(request)
        raw_body = await _read_bounded_body(request, MAX_PAYLOAD_BYTES)
        try:
            task_req = A2ATaskRequest.model_validate_json(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, ValidationError) as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

        now_ms = int(time.time() * 1000)
        ttl_ms = task_req.expires_at_ms - task_req.issued_at_ms
        if now_ms >= task_req.expires_at_ms or ttl_ms <= 0 or ttl_ms > 300_000:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="A2A task expired or invalid TTL")

        secret = settings.ad_guard_pilot_webhook_secret
        if secret is None or not secret.get_secret_value():
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Webhook secret missing")

        canonical = canonical_json_bytes(
            {
                "envelope": task_req.envelope.model_dump(mode="json"),
                "visited_agents": list(task_req.visited_agents),
                "parent_scopes": list(task_req.parent_scopes),
                "callback_url": task_req.callback_url,
                "issued_at_ms": task_req.issued_at_ms,
                "expires_at_ms": task_req.expires_at_ms,
            }
        )
        expected_sig = hmac.new(secret.get_secret_value().encode("utf-8"), canonical, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(task_req.signature, expected_sig):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid A2A HMAC signature")

        if task_req.envelope.tenant_id != principal.tenant_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-tenant A2A task forbidden")

        if task_req.envelope.target_agent in task_req.visited_agents:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A2A cycle detected in visited_agents")

        if not set(task_req.envelope.attenuated_scopes).issubset(set(task_req.parent_scopes)):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="A2A scope escalation forbidden")

        if task_req.callback_url is not None:
            try:
                validate_outbound_ssrf_url(task_req.callback_url, environment=settings.environment)
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        reg = agent_registry or (
            AgentRegistry(Path("config/agent_registry.yaml")) if Path("config/agent_registry.yaml").is_file() else None
        )
        if reg is not None:
            try:
                reg.assert_active(task_req.envelope.target_agent)
            except AgentKillSwitchError as exc:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

        return JSONResponse(
            status_code=status.HTTP_202_ACCEPTED,
            content={
                "status": "accepted",
                "task_id": task_req.envelope.task_id,
                "parent_trace_id": task_req.envelope.parent_trace_id,
                "next_hop_count": task_req.envelope.hop_count + 1,
            },
        )

    @app.post("/v1/plans/{plan_id}/resume")
    async def resume_plan(plan_id: str, request: Request) -> Response:
        principal = _authenticate(request)
        if hitl_store is None:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="HITL store not configured")
        raw_body = await _read_bounded_body(request, MAX_PAYLOAD_BYTES)
        try:
            body = HITLResumeRequest.model_validate_json(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, ValidationError) as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

        if body.reviewer_id is not None and body.reviewer_id != principal.principal_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="reviewer_id mismatch against authenticated principal",
            )

        try:
            if body.decision == "APPROVE":
                if not body.approval_token:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="approval_token required")
                result = await hitl_store.approve_and_resume_async(
                    checkpoint_id=body.checkpoint_id,
                    plan_id=plan_id,
                    reviewer_id=principal.principal_id,
                    approval_token=body.approval_token,
                )
            else:
                result = await asyncio.to_thread(
                    hitl_store.reject_with_feedback,
                    checkpoint_id=body.checkpoint_id,
                    plan_id=plan_id,
                    reviewer_id=principal.principal_id,
                    feedback=body.feedback or "Rejected via API",
                )
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except (ValueError, RuntimeError, TimeoutError) as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

        if result.plan_id != plan_id:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Checkpoint plan_id mismatch")

        return JSONResponse(status_code=status.HTTP_200_OK, content=result.model_dump(mode="json"))

    return app


def create_default_app() -> FastAPI:
    """Factory entrypoint for uvicorn (`ad_guard_pilot.mcp.server_sse:create_default_app`)."""
    from ad_guard_pilot.config import get_settings

    settings = get_settings()
    ledger_store = LedgerStore(settings.ledger_db_path)
    signing_secret = (
        settings.plan_signing_secret.get_secret_value()
        if settings.plan_signing_secret is not None
        else "dev-ephemeral-signing-secret-32-chars"
    )
    previous_secret = (
        settings.plan_signing_secret_previous.get_secret_value()
        if settings.plan_signing_secret_previous is not None
        else None
    )
    hitl_store = HITLStore(
        settings.ledger_db_path,
        signing_secret=signing_secret,
        previous_signing_secret=previous_secret,
    )
    return create_sse_app(settings=settings, ledger_store=ledger_store, hitl_store=hitl_store)
