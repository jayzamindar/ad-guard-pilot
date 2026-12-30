"""Google ADK-style typed agent primitives and Flash->Pro/Claude model tiering (Task 5.14)."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ToolContext(BaseModel):
    """Immutable ADK ToolContext with verified tenant/principal identity."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    tenant_id: str = Field(min_length=1)
    principal_id: str = Field(min_length=1)
    entitled_client_ids: tuple[str, ...] = Field(min_length=1)
    trace_id: str = Field(min_length=1)


class AgentResult(BaseModel):
    """Immutable output from an ADK agent execution."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    agent_name: str = Field(min_length=1)
    model_tier: Literal["FLASH", "PRO_REASONING"]
    output: dict[str, Any]


class ModelTierDecision(BaseModel):
    """Deterministic routing decision between FLASH and PRO_REASONING."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    tier: Literal["FLASH", "PRO_REASONING"]
    model_id: str = Field(min_length=1)
    escalation_reason: str | None = None


class ModelTierRouter:
    """Route between fast FLASH and high-reasoning PRO_REASONING models within budget."""

    def __init__(
        self,
        *,
        flash_model: str = "gemini-3.8-flash-high",
        pro_model: str = "vertex_ai/claude-sonnet-4-6",
        confidence_threshold: float = 0.75,
    ) -> None:
        self.flash_model = flash_model
        self.pro_model = pro_model
        self.confidence_threshold = confidence_threshold

    def select_model(
        self,
        *,
        risk_tier: int,
        confidence: float,
        schema_retry: bool = False,
        remaining_budget_usd: Decimal = Decimal("10.00"),
    ) -> ModelTierDecision:
        """Select FLASH or escalate to PRO_REASONING deterministically."""
        if remaining_budget_usd <= Decimal("0.00"):
            return ModelTierDecision(
                tier="FLASH",
                model_id=self.flash_model,
                escalation_reason="budget_exhausted_stay_flash",
            )
        if risk_tier >= 3:
            return ModelTierDecision(
                tier="PRO_REASONING",
                model_id=self.pro_model,
                escalation_reason=f"risk_tier_{risk_tier}_ge_3",
            )
        if confidence < self.confidence_threshold:
            return ModelTierDecision(
                tier="PRO_REASONING",
                model_id=self.pro_model,
                escalation_reason=f"confidence_{confidence:.2f}_lt_{self.confidence_threshold:.2f}",
            )
        if schema_retry:
            return ModelTierDecision(
                tier="PRO_REASONING",
                model_id=self.pro_model,
                escalation_reason="schema_grounding_retry",
            )
        return ModelTierDecision(tier="FLASH", model_id=self.flash_model)


class LlmAgent:
    """Typed single-agent primitive."""

    def __init__(self, *, name: str, handler: Callable[[ToolContext, dict[str, Any]], dict[str, Any]]) -> None:
        self.name = name
        self._handler = handler

    def run(
        self,
        ctx: ToolContext,
        payload: dict[str, Any],
        *,
        model_tier: Literal["FLASH", "PRO_REASONING"] = "FLASH",
    ) -> AgentResult:
        """Execute the agent handler with immutable ToolContext."""
        return AgentResult(agent_name=self.name, model_tier=model_tier, output=self._handler(ctx, payload))


class SequentialAgent:
    """Deterministic sequential pipeline of ADK agents."""

    def __init__(self, *, name: str, sub_agents: tuple[LlmAgent, ...]) -> None:
        self.name = name
        self.sub_agents = sub_agents

    def run(self, ctx: ToolContext, payload: dict[str, Any]) -> list[AgentResult]:
        """Run sub_agents sequentially, passing accumulated state forward."""
        results: list[AgentResult] = []
        current = dict(payload)
        for agent in self.sub_agents:
            res = agent.run(ctx, current)
            results.append(res)
            current.update(res.output)
        return results


class ParallelAgent:
    """Deterministic fan-out over independent ADK agents."""

    def __init__(self, *, name: str, sub_agents: tuple[LlmAgent, ...]) -> None:
        self.name = name
        self.sub_agents = sub_agents

    def run(self, ctx: ToolContext, payload: dict[str, Any]) -> list[AgentResult]:
        """Execute each sub-agent against the shared immutable ToolContext."""
        return [agent.run(ctx, payload) for agent in self.sub_agents]


class AgentTool:
    """Wrap an LlmAgent as an explicit Agent-as-a-Tool."""

    def __init__(self, *, agent: LlmAgent) -> None:
        self.agent = agent

    def invoke(self, ctx: ToolContext, payload: dict[str, Any]) -> AgentResult:
        """Invoke the wrapped agent as a tool."""
        return self.agent.run(ctx, payload)
