"""LLM reasoner, schema sanitizer, skills loader, callbacks, and prompt compiler package."""

from __future__ import annotations

from ad_guard_pilot.reasoner.callbacks import (
    ArtifactRef,
    ArtifactService,
    CallbackDecision,
    after_model_callback,
    before_model_callback,
    compact_session_history,
)
from ad_guard_pilot.reasoner.client import (
    CircuitBreakerTrippedError,
    PrimaryReasonerClient,
    ReasonerResponse,
    ResilientReasonerCascade,
    SessionBudgetTracker,
    StructuredDecision,
)
from ad_guard_pilot.reasoner.openrouter import OpenRouterFallbackClient, strip_think_and_fences
from ad_guard_pilot.reasoner.prompt_compiler import (
    compact_telemetry_batch,
    compile_untrusted_telemetry,
    estimate_tokens,
    read_bounded_file,
    sanitize_untrusted_text,
)
from ad_guard_pilot.reasoner.schema import ALLOWED_GEMINI_FIELDS, clean_gemini_schema
from ad_guard_pilot.reasoner.skills import SkillManifest, load_skill_manifest

__all__ = [
    "ALLOWED_GEMINI_FIELDS",
    "ArtifactRef",
    "ArtifactService",
    "CallbackDecision",
    "CircuitBreakerTrippedError",
    "OpenRouterFallbackClient",
    "PrimaryReasonerClient",
    "ReasonerResponse",
    "ResilientReasonerCascade",
    "SessionBudgetTracker",
    "SkillManifest",
    "StructuredDecision",
    "after_model_callback",
    "before_model_callback",
    "clean_gemini_schema",
    "compact_session_history",
    "compact_telemetry_batch",
    "compile_untrusted_telemetry",
    "estimate_tokens",
    "load_skill_manifest",
    "read_bounded_file",
    "sanitize_untrusted_text",
    "strip_think_and_fences",
]
