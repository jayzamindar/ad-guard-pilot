"""Dual-transport MCP server package."""

from __future__ import annotations

from ad_guard_pilot.mcp.server_sse import create_sse_server_info
from ad_guard_pilot.mcp.server_stdio import (
    MAX_PAYLOAD_BYTES,
    MCP_URI_PREFIX,
    MCPServerConfig,
    create_stdio_server_info,
)

__all__ = [
    "MAX_PAYLOAD_BYTES",
    "MCPServerConfig",
    "MCP_URI_PREFIX",
    "create_sse_server_info",
    "create_stdio_server_info",
]
