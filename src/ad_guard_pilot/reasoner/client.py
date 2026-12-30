"""Primary Gemini reasoner client, 3-tier resilience cascade, and circuit breakers."""

from __future__ import annotations

import json
import random
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ad_guard_pilot.config import Settings
from ad_guard_pilot.heuristics.engine import evaluate_campaign_heuristics
from ad_guard_pilot.models.actions import ActionType
from ad_guard_pilot.models.telemetry import CampaignTelemetry
from ad_guard_pilot.reasoner.openrouter import OpenRouterFallbackClient, TransportFn
from ad_guard_pilot.reasoner.prompt_compiler import compile_untrusted_telemetry
from ad_guard_pilot.reasoner.schema import clean_gemini_schema

RETRYABLE_HTTP_CODES = frozenset({429, 503})
MAX_RETRY_ATTEMPTS = 3
BASE_BACKOFF_SEC = 1.0
MAX_BACKOFF_SEC = 8.0


class ReasonerResponse(BaseModel):
    """Immutable structured reasoner output."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    model_name: str = Field(min_length=1)
    content: str = Field(min_length=1)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    tier_used: str = Field(default="primary")


class StructuredDecision(BaseModel):
    """Typed LLM structured decision validated against ActionType Enum."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    action_type: ActionType
    rationale: str = Field(min_length=1, max_length=2000)


class CircuitBreakerTrippedError(RuntimeError):
    """Raised when session token budget, daily USD spend, or RAM ceiling is breached."""


def get_process_rss_mb() -> float:
    """Return current process physical RSS in megabytes (cross-platform)."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class _ProcessMemoryCounters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = _ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        kernel32 = ctypes.windll.kernel32
        psapi = ctypes.windll.psapi
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(_ProcessMemoryCounters),
            wintypes.DWORD,
        ]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        handle = kernel32.GetCurrentProcess()
        if psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            return float(counters.WorkingSetSize) / (1024.0 * 1024.0)
        return 0.0

    try:
        with open("/proc/self/status", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    kb = int(line.split()[1])
                    return float(kb) / 1024.0
    except OSError:
        pass
    return 0.0


class SessionBudgetTracker:
    """Tracks cumulative session tokens and USD spend against circuit breaker limits."""

    def __init__(
        self,
        *,
        max_tokens: int = 500_000,
        daily_cost_limit_usd: Decimal = Decimal("10.00"),
        input_rate_per_1m: Decimal = Decimal("0.30"),
        output_rate_per_1m: Decimal = Decimal("2.50"),
    ) -> None:
        self.max_tokens = max_tokens
        self.daily_cost_limit_usd = daily_cost_limit_usd
        self.input_rate_per_1m = input_rate_per_1m
        self.output_rate_per_1m = output_rate_per_1m
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.total_cost_usd = Decimal("0.00")

    @property
    def total_tokens(self) -> int:
        """Return cumulative input + output tokens."""
        return self.total_input_tokens + self.total_output_tokens

    def check_limits(self) -> None:
        """Raise CircuitBreakerTrippedError if token or USD budget is breached."""
        if self.total_tokens >= self.max_tokens:
            raise CircuitBreakerTrippedError(f"Session token budget breached: {self.total_tokens} >= {self.max_tokens}")
        if self.total_cost_usd >= self.daily_cost_limit_usd:
            raise CircuitBreakerTrippedError(
                f"Daily API cost limit breached: ${self.total_cost_usd} >= ${self.daily_cost_limit_usd}"
            )

    def record(self, input_tokens: int, output_tokens: int) -> None:
        """Accumulate tokens and estimated USD cost."""
        self.total_input_tokens += max(0, input_tokens)
        self.total_output_tokens += max(0, output_tokens)
        in_cost = (Decimal(max(0, input_tokens)) / Decimal("1000000")) * self.input_rate_per_1m
        out_cost = (Decimal(max(0, output_tokens)) / Decimal("1000000")) * self.output_rate_per_1m
        self.total_cost_usd = (self.total_cost_usd + in_cost + out_cost).quantize(Decimal("0.0001"))


def _default_gemini_post(
    url: str, payload: dict[str, Any], headers: dict[str, str], timeout_sec: float
) -> tuple[int, str]:
    """Perform a UTF-8 JSON HTTP POST to Gemini API."""
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            return int(resp.status), resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read().decode("utf-8", errors="replace")


class PrimaryReasonerClient:
    """Primary LLM reasoner client bound to Settings with backoff and schema sanitization."""

    def __init__(
        self,
        settings: Settings,
        *,
        transport: TransportFn | None = None,
        sleep_fn: Callable[[float], None] | None = None,
        rng_fn: Callable[[float, float], float] | None = None,
    ) -> None:
        self.model_name = settings.gemini_model_name
        self.thinking_budget = settings.gemini_thinking_budget
        self.max_output_tokens = settings.gemini_max_output_tokens
        self._api_key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else None
        self._transport = transport or _default_gemini_post
        self._sleep = sleep_fn or time.sleep
        self._rng = rng_fn or random.uniform

    def generate(
        self,
        prompt: str,
        *,
        response_schema: dict[str, Any] | None = None,
        timeout_sec: float = 15.0,
    ) -> ReasonerResponse:
        """Invoke Gemini with 3-attempt exponential backoff + full jitter on HTTP 429/503."""
        if not self._api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured")

        generation_config: dict[str, Any] = {
            "maxOutputTokens": self.max_output_tokens,
            "thinkingConfig": {"thinkingBudget": self.thinking_budget},
            "responseMimeType": "application/json",
        }
        if response_schema is not None:
            generation_config["responseSchema"] = clean_gemini_schema(response_schema)

        payload: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": generation_config,
        }
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model_name}:generateContent?key={self._api_key}"
        )
        headers = {"Content-Type": "application/json"}

        last_error: Exception | None = None
        for attempt in range(MAX_RETRY_ATTEMPTS):
            try:
                status, raw_body = self._transport(url, payload, headers, timeout_sec)
            except (TimeoutError, OSError) as exc:
                last_error = exc
                if attempt < MAX_RETRY_ATTEMPTS - 1:
                    delay = self._rng(0.0, min(MAX_BACKOFF_SEC, BASE_BACKOFF_SEC * (2**attempt)))
                    self._sleep(max(0.0, delay))
                    continue
                raise

            if status in RETRYABLE_HTTP_CODES:
                last_error = RuntimeError(f"Gemini transient HTTP {status}")
                if attempt < MAX_RETRY_ATTEMPTS - 1:
                    delay = self._rng(0.0, min(MAX_BACKOFF_SEC, BASE_BACKOFF_SEC * (2**attempt)))
                    self._sleep(max(0.0, delay))
                    continue
                raise last_error

            if status >= 400:
                raise RuntimeError(f"Gemini HTTP {status}: {raw_body[:200]}")

            decoded = json.loads(raw_body)
            candidates = decoded.get("candidates") or []
            if not candidates:
                raise ValueError("Gemini returned empty candidates")
            parts = candidates[0].get("content", {}).get("parts") or []
            text = "".join(str(p.get("text", "")) for p in parts).strip()
            if not text:
                raise ValueError("Gemini returned empty text output")

            usage = decoded.get("usageMetadata") or {}
            return ReasonerResponse(
                model_name=self.model_name,
                content=text,
                input_tokens=int(usage.get("promptTokenCount", 0)),
                output_tokens=int(usage.get("candidatesTokenCount", 0)),
                tier_used="primary",
            )

        raise last_error or RuntimeError("Gemini failed after retries")


class ResilientReasonerCascade:
    """3-tier LLM cascade: Primary Gemini -> Secondary OpenRouter -> Tertiary Heuristics."""

    def __init__(
        self,
        settings: Settings,
        *,
        primary: PrimaryReasonerClient | None = None,
        secondary: OpenRouterFallbackClient | None = None,
        budget_tracker: SessionBudgetTracker | None = None,
        memory_probe_mb: Callable[[], float] | None = None,
    ) -> None:
        self.settings = settings
        self.primary = primary or PrimaryReasonerClient(settings)
        self.secondary = secondary or OpenRouterFallbackClient(settings)
        self.budget = budget_tracker or SessionBudgetTracker(
            max_tokens=settings.max_session_token_budget,
            daily_cost_limit_usd=settings.daily_api_cost_limit_usd,
        )
        self._memory_probe_mb = memory_probe_mb or get_process_rss_mb
        self.cascade_events: list[str] = []

    def _check_ram_and_budget(self) -> None:
        rss_mb = self._memory_probe_mb()
        if rss_mb >= float(self.settings.ram_watchdog_mb):
            raise CircuitBreakerTrippedError(
                f"RAM ceiling watchdog triggered: {rss_mb:.1f}MB >= {self.settings.ram_watchdog_mb}MB"
            )
        self.budget.check_limits()

    def reason_campaign(self, telemetry: CampaignTelemetry) -> ReasonerResponse:
        """Evaluate campaign telemetry across Primary -> Secondary -> Tertiary cascade."""
        prompt = compile_untrusted_telemetry(telemetry.model_dump_json())
        schema = StructuredDecision.model_json_schema()

        try:
            self._check_ram_and_budget()
            primary_resp = self.primary.generate(prompt, response_schema=schema)
            StructuredDecision.model_validate_json(primary_resp.content)
            self.budget.record(primary_resp.input_tokens, primary_resp.output_tokens)
            return primary_resp
        except Exception as exc:
            self.cascade_events.append(f"primary_failed:{type(exc).__name__}")

        try:
            self._check_ram_and_budget()
            sec_text, in_tok, out_tok = self.secondary.generate(prompt)
            StructuredDecision.model_validate_json(sec_text)
            self.budget.record(in_tok, out_tok)
            return ReasonerResponse(
                model_name=self.secondary.model_name,
                content=sec_text,
                input_tokens=in_tok,
                output_tokens=out_tok,
                tier_used="secondary",
            )
        except (Exception, ValidationError) as exc:
            self.cascade_events.append(f"secondary_failed:{type(exc).__name__}")

        heuristic_eval = evaluate_campaign_heuristics(telemetry)
        decision = StructuredDecision(
            action_type=heuristic_eval.recommended_action,
            rationale=heuristic_eval.rationale,
        )
        return ReasonerResponse(
            model_name="deterministic-heuristics-v1",
            content=decision.model_dump_json(),
            input_tokens=0,
            output_tokens=0,
            tier_used="tertiary",
        )
