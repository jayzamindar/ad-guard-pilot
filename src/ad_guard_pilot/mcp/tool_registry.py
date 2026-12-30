"""Progressive tool disclosure, agent kill-switch registry, split gateways, JIT creds, and rate limiting."""

from __future__ import annotations

import hashlib
import math
import re
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from ad_guard_pilot.guardrails.cedar import CedarDecision, PolicyForbiddenError
from ad_guard_pilot.ledger.store import PrincipalRecord

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


class AgentRegistryEntry(BaseModel):
    """Immutable agent status entry from config/agent_registry.yaml."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    agent_id: str = Field(min_length=1)
    status: Literal["ACTIVE", "QUARANTINED"]
    role: str = Field(min_length=1)
    max_hop_count: int = Field(ge=0, le=5)
    allowed_scopes: tuple[str, ...]


class AgentKillSwitchError(PermissionError):
    """Raised when an agent is QUARANTINED or missing from agent_registry.yaml."""


class AgentRegistry:
    """Fail-closed agent kill-switch registry backed by config/agent_registry.yaml."""

    def __init__(self, registry_path: Path = Path("config/agent_registry.yaml")) -> None:
        self.registry_path = registry_path

    def load_entries(self) -> dict[str, AgentRegistryEntry]:
        """Load and validate all agent entries from YAML."""
        if not self.registry_path.is_file():
            raise FileNotFoundError(f"Agent registry missing: {self.registry_path}")
        raw = yaml.safe_load(self.registry_path.read_text(encoding="utf-8")) or {}
        agents_raw = raw.get("agents", {})
        entries: dict[str, AgentRegistryEntry] = {}
        for agent_id, cfg in agents_raw.items():
            entries[str(agent_id)] = AgentRegistryEntry(
                agent_id=str(agent_id),
                status=cfg["status"],
                role=str(cfg["role"]),
                max_hop_count=int(cfg.get("max_hop_count", 5)),
                allowed_scopes=tuple(cfg.get("allowed_scopes", ())),
            )
        return entries

    def assert_active(self, agent_id: str) -> AgentRegistryEntry:
        """Fail-closed check: require agent_id to exist and have status == ACTIVE."""
        entries = self.load_entries()
        entry = entries.get(agent_id)
        if entry is None:
            raise AgentKillSwitchError(f"Agent '{agent_id}' not registered in {self.registry_path}")
        if entry.status != "ACTIVE":
            raise AgentKillSwitchError(f"Agent '{agent_id}' is {entry.status}; execution blocked")
        return entry


class MCPToolDefinition(BaseModel):
    """Immutable MCP tool definition partitioned by read-gateway or ops-gateway."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    gateway_role: Literal["read-gateway", "ops-gateway"]
    risk_tier: int = Field(ge=1, le=5)
    required_scope: str = Field(min_length=1)
    input_schema: dict[str, Any]


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _cosine_tf(q_counts: Counter[str], d_counts: Counter[str]) -> float:
    if not q_counts or not d_counts:
        return 0.0
    dot = sum(q_counts[t] * d_counts[t] for t in q_counts if t in d_counts)
    if dot == 0:
        return 0.0
    q_norm = math.sqrt(sum(v * v for v in q_counts.values()))
    d_norm = math.sqrt(sum(v * v for v in d_counts.values()))
    return dot / (q_norm * d_norm)


class ProgressiveToolRouter:
    """Lexical + cosine MCP tool-discovery router injecting top K=2..3 schemas per turn."""

    def __init__(self, tools: tuple[MCPToolDefinition, ...]) -> None:
        self._tools = tools

    def all_tools(self) -> tuple[MCPToolDefinition, ...]:
        """Return all registered tool definitions."""
        return self._tools

    def get_tool(self, name: str) -> MCPToolDefinition | None:
        """Lookup a tool definition by exact name."""
        for tool in self._tools:
            if tool.name == name:
                return tool
        return None

    def discover(
        self,
        query: str,
        *,
        top_k: int = 3,
        gateway_role: Literal["read-gateway", "ops-gateway"] | None = None,
    ) -> list[MCPToolDefinition]:
        """Select top K (clamped to 2..3) relevant tools for progressive disclosure."""
        k = max(2, min(top_k, 3))
        candidates = [t for t in self._tools if gateway_role is None or t.gateway_role == gateway_role]
        q_tokens = _tokenize(query)
        q_counts = Counter(q_tokens)

        scored: list[tuple[float, int, MCPToolDefinition]] = []
        for idx, tool in enumerate(candidates):
            doc_text = f"{tool.name.replace('_', ' ')} {tool.description} {tool.required_scope}"
            d_tokens = _tokenize(doc_text)
            d_counts = Counter(d_tokens)
            cos = _cosine_tf(q_counts, d_counts)
            bm25_lite = sum(1.0 for t in set(q_tokens) if t in d_counts) / max(1, len(set(q_tokens)))
            score = 0.6 * cos + 0.4 * bm25_lite
            scored.append((score, -idx, tool))

        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [item[2] for item in scored[:k]]


class JITCredential(BaseModel):
    """Single-use, scope-attenuated JIT credential (<= 300s TTL, never logged)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    token_id: str = Field(min_length=8)
    principal_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    scopes: tuple[str, ...]
    issued_at_ms: int
    expires_at_ms: int
    ephemeral_secret: SecretStr


class JITCredentialBroker:
    """Broker short-lived JIT credentials only after Cedar ALLOW."""

    def __init__(self, *, max_ttl_sec: int = 300) -> None:
        self._max_ttl_sec = min(max_ttl_sec, 300)

    def issue(
        self,
        *,
        principal: PrincipalRecord,
        cedar_decision: CedarDecision,
        requested_scopes: tuple[str, ...],
        ttl_sec: int = 120,
    ) -> JITCredential:
        """Issue a single-use JIT credential if Cedar returned ALLOW."""
        if not cedar_decision.allowed or cedar_decision.decision != "ALLOW":
            raise PolicyForbiddenError(f"JIT credential denied by Cedar: {cedar_decision.reason}")
        bounded_ttl = max(1, min(ttl_sec, self._max_ttl_sec))
        now_ms = int(time.time() * 1000)
        raw_secret = hashlib.sha256(
            f"{uuid.uuid4()}:{principal.principal_id}:{principal.tenant_id}:{now_ms}".encode()
        ).hexdigest()
        return JITCredential(
            token_id=f"jit-{uuid.uuid4().hex[:12]}",
            principal_id=principal.principal_id,
            tenant_id=principal.tenant_id,
            scopes=requested_scopes,
            issued_at_ms=now_ms,
            expires_at_ms=now_ms + bounded_ttl * 1000,
            ephemeral_secret=SecretStr(raw_secret),
        )


class TokenBucketRateLimiter:
    """Per-(tenant_id, session_id) token-bucket rate limiter."""

    def __init__(self, *, capacity: float = 10.0, refill_per_sec: float = 2.0) -> None:
        self.capacity = capacity
        self.refill_per_sec = refill_per_sec
        self._buckets: dict[tuple[str, str], tuple[float, float]] = {}

    def allow(self, *, tenant_id: str, session_id: str, cost: float = 1.0, now: float | None = None) -> bool:
        """Consume tokens for (tenant_id, session_id) and return True if allowed."""
        key = (tenant_id, session_id)
        ts = now if now is not None else time.monotonic()
        tokens, last_ts = self._buckets.get(key, (self.capacity, ts))
        elapsed = max(0.0, ts - last_ts)
        tokens = min(self.capacity, tokens + elapsed * self.refill_per_sec)
        if tokens < cost:
            self._buckets[key] = (tokens, ts)
            return False
        self._buckets[key] = (tokens - cost, ts)
        return True


def build_default_mcp_tools() -> tuple[MCPToolDefinition, ...]:
    """Return canonical Ad Guard Pilot tools partitioned across read-gateway and ops-gateway."""
    return (
        MCPToolDefinition(
            name="read_campaign_pacing",
            description="Read daily budget pacing, spend, CPA, and target CPA for a tenant campaign.",
            gateway_role="read-gateway",
            risk_tier=1,
            required_scope="ad:read",
            input_schema={
                "type": "object",
                "properties": {
                    "client_id": {"type": "string"},
                    "campaign_id": {"type": "string"},
                },
                "required": ["client_id", "campaign_id"],
            },
        ),
        MCPToolDefinition(
            name="validate_brief_nomenclature",
            description="Validate Horizon Media campaign brief nomenclature and taxonomy compliance.",
            gateway_role="read-gateway",
            risk_tier=1,
            required_scope="ad:read",
            input_schema={
                "type": "object",
                "properties": {
                    "client_id": {"type": "string"},
                    "brief_name": {"type": "string"},
                },
                "required": ["client_id", "brief_name"],
            },
        ),
        MCPToolDefinition(
            name="analyze_cpa_anomaly",
            description="Analyze CPA anomalies and pacing variance across Spectrum, SharkNinja, or Tropical Smoothie Cafe.",
            gateway_role="read-gateway",
            risk_tier=1,
            required_scope="ad:analyze",
            input_schema={
                "type": "object",
                "properties": {
                    "client_id": {"type": "string"},
                    "connector": {"type": "string"},
                },
                "required": ["client_id"],
            },
        ),
        MCPToolDefinition(
            name="rebalance_micro_budget",
            description="Execute low-risk micro-budget rebalance within safety floors.",
            gateway_role="ops-gateway",
            risk_tier=2,
            required_scope="ad:propose",
            input_schema={
                "type": "object",
                "properties": {
                    "client_id": {"type": "string"},
                    "campaign_id": {"type": "string"},
                    "delta_amount_usd": {"type": "string"},
                },
                "required": ["client_id", "campaign_id", "delta_amount_usd"],
            },
        ),
        MCPToolDefinition(
            name="propose_budget_shift",
            description="Propose a high-risk budget shift requiring HITL controller approval.",
            gateway_role="ops-gateway",
            risk_tier=3,
            required_scope="ad:propose",
            input_schema={
                "type": "object",
                "properties": {
                    "client_id": {"type": "string"},
                    "campaign_id": {"type": "string"},
                    "delta_amount_usd": {"type": "string"},
                },
                "required": ["client_id", "campaign_id", "delta_amount_usd"],
            },
        ),
        MCPToolDefinition(
            name="execute_media_buy",
            description="Execute critical media buy mutation after verified HITL checkpoint and Cedar ALLOW.",
            gateway_role="ops-gateway",
            risk_tier=4,
            required_scope="ad:execute",
            input_schema={
                "type": "object",
                "properties": {
                    "plan_id": {"type": "string"},
                    "checkpoint_id": {"type": "string"},
                },
                "required": ["plan_id", "checkpoint_id"],
            },
        ),
    )
