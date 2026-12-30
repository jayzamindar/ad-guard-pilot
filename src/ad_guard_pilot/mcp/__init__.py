"""Dual-transport MCP server, progressive tool router, and A2A gateway package."""

from __future__ import annotations

from ad_guard_pilot.mcp.server_sse import (
    A2ATaskRequest,
    HITLResumeRequest,
    SensitiveQueryParamFilter,
    create_default_app,
    create_sse_app,
    create_sse_server_info,
    validate_outbound_ssrf_url,
)
from ad_guard_pilot.mcp.server_stdio import (
    MAX_PAYLOAD_BYTES,
    MCP_URI_PREFIX,
    SUPPORTED_PROTOCOL_VERSION,
    MCPDispatcher,
    MCPServerConfig,
    create_stdio_server_info,
    serve_stdio,
    validate_ad_uri,
)
from ad_guard_pilot.mcp.tool_registry import (
    AgentKillSwitchError,
    AgentRegistry,
    AgentRegistryEntry,
    JITCredential,
    JITCredentialBroker,
    MCPToolDefinition,
    ProgressiveToolRouter,
    TokenBucketRateLimiter,
    build_default_mcp_tools,
)

__all__ = [
    "A2ATaskRequest",
    "AgentKillSwitchError",
    "AgentRegistry",
    "AgentRegistryEntry",
    "HITLResumeRequest",
    "JITCredential",
    "JITCredentialBroker",
    "MAX_PAYLOAD_BYTES",
    "MCPDispatcher",
    "MCPServerConfig",
    "MCPToolDefinition",
    "MCP_URI_PREFIX",
    "ProgressiveToolRouter",
    "SUPPORTED_PROTOCOL_VERSION",
    "SensitiveQueryParamFilter",
    "TokenBucketRateLimiter",
    "build_default_mcp_tools",
    "create_default_app",
    "create_sse_app",
    "create_sse_server_info",
    "create_stdio_server_info",
    "serve_stdio",
    "validate_ad_uri",
    "validate_outbound_ssrf_url",
]
