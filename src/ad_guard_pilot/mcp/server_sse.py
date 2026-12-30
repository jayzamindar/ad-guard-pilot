"""SSE HTTP MCP transport configuration."""

from __future__ import annotations

from ad_guard_pilot.config import Settings
from ad_guard_pilot.mcp.server_stdio import MAX_PAYLOAD_BYTES, MCP_URI_PREFIX, MCPServerConfig


def create_sse_server_info(settings: Settings, *, gateway_role: str = "ops-gateway") -> MCPServerConfig:
    """Return SSE MCP server configuration bound to runtime settings."""
    _ = settings.sse_drain_timeout_sec
    return MCPServerConfig(
        transport="sse",
        uri_prefix=MCP_URI_PREFIX,
        max_payload_bytes=MAX_PAYLOAD_BYTES,
        gateway_role=gateway_role,
    )
