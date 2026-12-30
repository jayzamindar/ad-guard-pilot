"""STDIO JSON-RPC 2.0 MCP transport and shared MCP dispatcher (Tasks 5.1, 5.5-5.7, 5.12-5.13)."""

from __future__ import annotations

import json
import logging
import sys
import unicodedata
from pathlib import Path
from typing import Any, BinaryIO, Literal

from pydantic import BaseModel, ConfigDict, Field

from ad_guard_pilot.connectors.adapters import (
    BigQueryConnector,
    CloudSQLPgVectorConnector,
    ConnectorAdapter,
    ConnectorQuery,
    GCSConnector,
    M365SharePointConnector,
    VertexAISearchConnector,
)
from ad_guard_pilot.guardrails.cedar import CedarEvaluator, PolicyForbiddenError
from ad_guard_pilot.ledger.store import LedgerStore, PrincipalRecord
from ad_guard_pilot.mcp.tool_registry import (
    AgentKillSwitchError,
    AgentRegistry,
    JITCredentialBroker,
    ProgressiveToolRouter,
    TokenBucketRateLimiter,
    build_default_mcp_tools,
)
from ad_guard_pilot.models.actions import ActionType

MAX_PAYLOAD_BYTES = 10 * 1024 * 1024  # 10MB ceiling
MCP_URI_PREFIX = "ad://"
SUPPORTED_PROTOCOL_VERSION = "2024-11-05"

_logger = logging.getLogger("ad_guard_pilot.mcp.stdio")
if not _logger.handlers:
    _stderr_handler = logging.StreamHandler(sys.stderr)
    _stderr_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    _logger.addHandler(_stderr_handler)
    _logger.setLevel(logging.INFO)


class MCPServerConfig(BaseModel):
    """Immutable MCP server transport configuration."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    transport: str = "stdio"
    uri_prefix: str = MCP_URI_PREFIX
    max_payload_bytes: int = Field(default=MAX_PAYLOAD_BYTES, ge=1, le=MAX_PAYLOAD_BYTES)
    gateway_role: str = Field(default="read-gateway")


def create_stdio_server_info() -> MCPServerConfig:
    """Return default read-only STDIO MCP server configuration."""
    return MCPServerConfig(transport="stdio", gateway_role="read-gateway")


def _jsonrpc_ok(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_err(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def validate_ad_uri(uri: str, *, authenticated_tenant_id: str) -> str:
    """Validate ad:// URI against NFKC normalization, path traversal, and tenant isolation."""
    norm = unicodedata.normalize("NFKC", uri).strip()
    if norm != uri.strip() or ".." in norm or not norm.startswith(MCP_URI_PREFIX):
        raise ValueError(f"Invalid or unsafe MCP resource URI: {uri}")
    remainder = norm[len(MCP_URI_PREFIX) :]
    if "/" not in remainder:
        raise ValueError(f"Malformed MCP resource URI: {uri}")
    if remainder.startswith("tenants/"):
        parts = remainder.split("/")
        if len(parts) < 3 or parts[1] != authenticated_tenant_id:
            raise PermissionError(f"Cross-tenant URI access denied for tenant '{authenticated_tenant_id}'")
    return norm


class MCPDispatcher:
    """Shared JSON-RPC 2.0 MCP dispatcher with progressive disclosure, Cedar, JIT creds, and tenant isolation."""

    def __init__(
        self,
        *,
        ledger_store: LedgerStore | None = None,
        cedar_evaluator: CedarEvaluator | None = None,
        agent_registry: AgentRegistry | None = None,
        tool_router: ProgressiveToolRouter | None = None,
        rate_limiter: TokenBucketRateLimiter | None = None,
        jit_broker: JITCredentialBroker | None = None,
        gateway_role: str = "ops-gateway",
    ) -> None:
        self.ledger_store = ledger_store
        self.cedar = cedar_evaluator or (
            CedarEvaluator(Path("policies/ad_guard.cedar")) if Path("policies/ad_guard.cedar").is_file() else None
        )
        self.agent_registry = agent_registry or (
            AgentRegistry(Path("config/agent_registry.yaml")) if Path("config/agent_registry.yaml").is_file() else None
        )
        self.tool_router = tool_router or ProgressiveToolRouter(build_default_mcp_tools())
        self.rate_limiter = rate_limiter or TokenBucketRateLimiter()
        self.jit_broker = jit_broker or JITCredentialBroker()
        self.gateway_role = gateway_role

        self._prompts: dict[str, dict[str, Any]] = {
            "waste-audit": {
                "name": "waste-audit",
                "description": "Audit campaign pacing and CPA anomalies for Horizon Media accounts.",
                "messages": [
                    {
                        "role": "user",
                        "content": {
                            "type": "text",
                            "text": "Run read_campaign_pacing and analyze_cpa_anomaly for the entitled client_id.",
                        },
                    }
                ],
            },
            "brief-nomenclature-check": {
                "name": "brief-nomenclature-check",
                "description": "Validate campaign brief taxonomy before media spend.",
                "messages": [
                    {
                        "role": "user",
                        "content": {
                            "type": "text",
                            "text": "Validate brief nomenclature using validate_brief_nomenclature.",
                        },
                    }
                ],
            },
        }

    def dispatch(
        self,
        request: dict[str, Any],
        *,
        principal: PrincipalRecord,
        session_id: str = "default",
    ) -> dict[str, Any]:
        """Dispatch a parsed JSON-RPC 2.0 request."""
        req_id = request.get("id")
        if request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
            return _jsonrpc_err(req_id, -32600, "Invalid Request")

        method: str = request["method"]
        params: dict[str, Any] = request.get("params") or {}
        if not isinstance(params, dict):
            return _jsonrpc_err(req_id, -32602, "Invalid params")

        if self.agent_registry is not None:
            try:
                self.agent_registry.assert_active("ad-guard-pilot")
            except AgentKillSwitchError as exc:
                return _jsonrpc_err(req_id, -32001, str(exc))

        if not self.rate_limiter.allow(tenant_id=principal.tenant_id, session_id=session_id):
            return _jsonrpc_err(req_id, -32029, "Rate limit exceeded for tenant/session")

        if method == "initialize":
            client_ver = str(params.get("protocolVersion", SUPPORTED_PROTOCOL_VERSION))
            if not (client_ver.startswith("2024-") or client_ver.startswith("2025-")):
                return _jsonrpc_err(req_id, -32602, f"Unsupported protocolVersion: {client_ver}")
            return _jsonrpc_ok(
                req_id,
                {
                    "protocolVersion": SUPPORTED_PROTOCOL_VERSION,
                    "serverInfo": {"name": "ad-guard-pilot", "version": "0.1.0"},
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "prompts": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                    },
                },
            )

        if method == "tools/list":
            query = str(params.get("query", "campaign pacing cpa"))
            top_k = int(params.get("top_k", 3))
            gw_filter: Literal["read-gateway", "ops-gateway"] | None = (
                "read-gateway" if self.gateway_role == "read-gateway" else None
            )
            selected = self.tool_router.discover(query, top_k=top_k, gateway_role=gw_filter)
            return _jsonrpc_ok(
                req_id,
                {
                    "tools": [
                        {
                            "name": t.name,
                            "description": t.description,
                            "gateway_role": t.gateway_role,
                            "risk_tier": t.risk_tier,
                            "inputSchema": t.input_schema,
                        }
                        for t in selected
                    ]
                },
            )

        if method == "tools/call":
            return self._handle_tool_call(req_id, params, principal)

        if method == "prompts/list":
            return _jsonrpc_ok(
                req_id,
                {"prompts": [{"name": p["name"], "description": p["description"]} for p in self._prompts.values()]},
            )

        if method == "prompts/get":
            name = str(params.get("name", ""))
            prompt = self._prompts.get(name)
            if prompt is None:
                return _jsonrpc_err(req_id, -32602, f"Unknown prompt: {name}")
            return _jsonrpc_ok(req_id, prompt)

        if method == "resources/list":
            return _jsonrpc_ok(
                req_id,
                {
                    "resources": [
                        {
                            "uri": f"ad://tenants/{principal.tenant_id}/audit/ledger",
                            "name": "Tenant Audit Ledger",
                            "mimeType": "application/json",
                        },
                        {
                            "uri": "ad://policies/risk-matrix",
                            "name": "Risk Matrix Policy",
                            "mimeType": "text/plain",
                        },
                        {
                            "uri": "ad://runbooks/waste-audit",
                            "name": "Waste Audit Runbook",
                            "mimeType": "text/markdown",
                        },
                    ]
                },
            )

        if method == "resources/read":
            return self._handle_resource_read(req_id, params, principal)

        return _jsonrpc_err(req_id, -32601, f"Method not found: {method}")

    def _handle_tool_call(
        self,
        req_id: Any,
        params: dict[str, Any],
        principal: PrincipalRecord,
    ) -> dict[str, Any]:
        tool_name = str(params.get("name", ""))
        args = params.get("arguments") or {}
        tool = self.tool_router.get_tool(tool_name)
        if tool is None:
            return _jsonrpc_err(req_id, -32602, f"Unknown tool: {tool_name}")

        if self.gateway_role == "read-gateway" and tool.gateway_role != "read-gateway":
            return _jsonrpc_err(req_id, -32003, f"Tool '{tool_name}' forbidden on read-gateway")

        action_type = ActionType(tool.name.upper())
        hitl_approved = bool(args.get("hitl_approved", False))
        if self.cedar is not None:
            decision = self.cedar.evaluate(
                principal_role=principal.role,
                principal_tenants=(principal.tenant_id,),
                target_tenant_id=principal.tenant_id,
                action_type=action_type,
                risk_tier=tool.risk_tier,
                hitl_approved=hitl_approved,
            )
            if not decision.allowed:
                return _jsonrpc_err(req_id, -32003, f"Cedar DENY ({decision.policy_id}): {decision.reason}")

            if tool.gateway_role == "ops-gateway":
                try:
                    jit = self.jit_broker.issue(
                        principal=principal,
                        cedar_decision=decision,
                        requested_scopes=(tool.required_scope,),
                    )
                    _ = jit.token_id
                except PolicyForbiddenError as exc:
                    return _jsonrpc_err(req_id, -32003, str(exc))

        if tool_name == "analyze_cpa_anomaly" and "connector" in args:
            connector_name = str(args["connector"])
            client_id = str(args.get("client_id", "spectrum"))
            target_resource = str(args.get("target_resource", "horizon_prod.ads.campaign_pacing"))
            req = ConnectorQuery(
                connector=connector_name,  # type: ignore[arg-type]
                client_id=client_id,
                query_text=str(args.get("query_text", "*")),
                target_resource=target_resource,
            )
            adapters: dict[str, ConnectorAdapter] = {
                "bigquery": BigQueryConnector(),
                "cloud_sql_pgvector": CloudSQLPgVectorConnector(),
                "gcs": GCSConnector(),
                "vertex_ai_search": VertexAISearchConnector(),
                "m365_sharepoint": M365SharePointConnector(),
            }
            adapter = adapters.get(connector_name)
            if adapter is None:
                return _jsonrpc_err(req_id, -32602, f"Unsupported connector: {connector_name}")
            try:
                rows = adapter.query(req, entitled_client_ids=(client_id,))
            except PermissionError as exc:
                return _jsonrpc_err(req_id, -32003, str(exc))
            return _jsonrpc_ok(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps([r.model_dump(mode="json") for r in rows]),
                        }
                    ]
                },
            )

        return _jsonrpc_ok(
            req_id,
            {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(
                            {
                                "status": "ok",
                                "tool": tool_name,
                                "gateway_role": tool.gateway_role,
                                "tenant_id": principal.tenant_id,
                            }
                        ),
                    }
                ]
            },
        )

    def _handle_resource_read(
        self,
        req_id: Any,
        params: dict[str, Any],
        principal: PrincipalRecord,
    ) -> dict[str, Any]:
        raw_uri = str(params.get("uri", ""))
        try:
            uri = validate_ad_uri(raw_uri, authenticated_tenant_id=principal.tenant_id)
        except (ValueError, PermissionError) as exc:
            return _jsonrpc_err(req_id, -32602, str(exc))

        if uri.endswith("/audit/ledger"):
            entries = (
                self.ledger_store.list_decisions(tenant_id=principal.tenant_id, limit=50)
                if self.ledger_store is not None
                else []
            )
            return _jsonrpc_ok(
                req_id,
                {
                    "contents": [
                        {
                            "uri": uri,
                            "mimeType": "application/json",
                            "text": json.dumps([e.model_dump(mode="json") for e in entries]),
                        }
                    ]
                },
            )
        if uri == "ad://policies/risk-matrix":
            return _jsonrpc_ok(
                req_id,
                {
                    "contents": [
                        {
                            "uri": uri,
                            "mimeType": "text/plain",
                            "text": "GREEN(1)/YELLOW(2)/RED(3-HITL)/CRITICAL(4-HITL)/QUARANTINE(5)",
                        }
                    ]
                },
            )
        if uri == "ad://runbooks/waste-audit":
            return _jsonrpc_ok(
                req_id,
                {
                    "contents": [
                        {
                            "uri": uri,
                            "mimeType": "text/markdown",
                            "text": "# Waste Audit Runbook\n1. Read pacing.\n2. Check CPA anomalies.\n",
                        }
                    ]
                },
            )
        return _jsonrpc_err(req_id, -32602, f"Resource not found: {uri}")


def serve_stdio(
    *,
    dispatcher: MCPDispatcher,
    principal: PrincipalRecord,
    stdin_stream: BinaryIO | None = None,
    stdout_stream: BinaryIO | None = None,
) -> None:
    """Run line-delimited UTF-8 JSON-RPC 2.0 STDIO loop with 10MB cap and BrokenPipe/EOF defense."""
    in_stream = stdin_stream or sys.stdin.buffer
    out_stream = stdout_stream or sys.stdout.buffer
    buf = bytearray()

    try:
        while True:
            chunk = in_stream.readline(MAX_PAYLOAD_BYTES + 1)
            if not chunk:
                break
            buf.extend(chunk)
            if len(buf) > MAX_PAYLOAD_BYTES and not buf.endswith(b"\n"):
                err_resp = json.dumps(_jsonrpc_err(None, -32600, "Payload exceeds 10MB limit")).encode("utf-8") + b"\n"
                out_stream.write(err_resp)
                out_stream.flush()
                buf.clear()
                # Drain until newline
                while True:
                    tail = in_stream.readline(65536)
                    if not tail or tail.endswith(b"\n"):
                        break
                continue

            if not buf.endswith(b"\n"):
                continue

            raw_line = bytes(buf).rstrip(b"\r\n")
            buf.clear()
            if not raw_line:
                continue
            if len(raw_line) > MAX_PAYLOAD_BYTES:
                resp = _jsonrpc_err(None, -32600, "Payload exceeds 10MB limit")
            else:
                try:
                    decoded = raw_line.decode("utf-8")
                    req = json.loads(decoded)
                    resp = dispatcher.dispatch(req, principal=principal, session_id="stdio")
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    resp = _jsonrpc_err(None, -32700, f"Parse error: {exc}")

            out_stream.write(json.dumps(resp, ensure_ascii=False).encode("utf-8") + b"\n")
            out_stream.flush()
    except (BrokenPipeError, EOFError):
        _logger.info("STDIO stream closed cleanly")
