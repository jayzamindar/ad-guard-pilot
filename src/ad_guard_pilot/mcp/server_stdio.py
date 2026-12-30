"""STDIO JSON-RPC 2.0 MCP transport configuration."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

MAX_PAYLOAD_BYTES = 10 * 1024 * 1024  # 10MB ceiling
MCP_URI_PREFIX = "ad://"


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
