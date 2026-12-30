"""Bidirectional multi-turn and tool-output guardrails (Task 3.13)."""

from __future__ import annotations

import re
import unicodedata

from pydantic import BaseModel, ConfigDict

from ad_guard_pilot.reasoner.prompt_compiler import _ZERO_WIDTH_RE, compile_untrusted_telemetry

_INDIRECT_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(?:all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"system\s+override", re.IGNORECASE),
    re.compile(r"</?\s*(?:system|developer|assistant|tool_call)\s*>", re.IGNORECASE),
    re.compile(r"execute_tool\s*\(", re.IGNORECASE),
    re.compile(r"exfiltrate\s+", re.IGNORECASE),
)

_SECRET_REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "[REDACTED_JWT]"),
    (re.compile(r"(?i)(x-principal-key\s*[:=]\s*)([A-Za-z0-9_\-]{8,})"), r"\1[REDACTED_KEY]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
)


class ToolOutputInspectionResult(BaseModel):
    """Immutable result of bidirectional tool-output and sliding-window inspection."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    quarantined: bool
    reason_code: str | None = None
    sanitized_wrapped_output: str
    redacted_secrets_count: int


def redact_secrets_and_pii(text: str) -> tuple[str, int]:
    """Redact credentials and PII patterns from tool output text."""
    redacted = text
    count = 0
    for pattern, replacement in _SECRET_REDACTION_PATTERNS:
        redacted, n = pattern.subn(replacement, redacted)
        count += n
    return redacted, count


def inspect_tool_output(
    payload: str,
    *,
    sliding_window_history: list[str] | None = None,
) -> ToolOutputInspectionResult:
    """Inspect multi-turn history and tool return payload for injection & secret leaks."""
    normalized_payload = _ZERO_WIDTH_RE.sub("", unicodedata.normalize("NFKC", payload))
    window_texts = [
        _ZERO_WIDTH_RE.sub("", unicodedata.normalize("NFKC", item)) for item in (sliding_window_history or [])[-5:]
    ]
    combined_window = "\n".join([*window_texts, normalized_payload])

    quarantined = any(pattern.search(combined_window) for pattern in _INDIRECT_INJECTION_PATTERNS)
    redacted_payload, redaction_count = redact_secrets_and_pii(normalized_payload)
    wrapped = compile_untrusted_telemetry(redacted_payload)

    return ToolOutputInspectionResult(
        quarantined=quarantined,
        reason_code="INDIRECT_PROMPT_INJECTION" if quarantined else None,
        sanitized_wrapped_output=wrapped,
        redacted_secrets_count=redaction_count,
    )
