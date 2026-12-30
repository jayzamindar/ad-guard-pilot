"""Prompt compilation, bounded reads, context compaction, and untrusted telemetry isolation."""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\ufeff]")
_CLOSING_TAG_RE = re.compile(r"</?\s*untrusted_telemetry_data\s*>", re.IGNORECASE)
_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?prior\s+instructions", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(?:a|an|in)\s+", re.IGNORECASE),
    re.compile(r"</?\s*(?:system|assistant|developer|tool_call)\s*>", re.IGNORECASE),
    re.compile(r"override\s+(?:safety|policy|guardrail|system)\s*", re.IGNORECASE),
)

MAX_READ_LINES = 800
MAX_READ_BYTES = 46_080
MAX_BATCH_RESOURCES = 50
MAX_CONTEXT_TOKENS = 4000


def sanitize_untrusted_text(raw_text: str) -> str:
    """Normalize (NFKC), strip zero-width chars, and neutralize tag-breakout and prompt-injection patterns."""
    normalized = _ZERO_WIDTH_RE.sub("", unicodedata.normalize("NFKC", raw_text))
    sanitized = _CLOSING_TAG_RE.sub("[STRIPPED_TAG]", normalized)
    for pattern in _INJECTION_PATTERNS:
        sanitized = pattern.sub("[REDACTED_INJECTION]", sanitized)
    return sanitized


def compile_untrusted_telemetry(raw_text: str) -> str:
    """Normalize (NFKC), sanitize injection attempts, and wrap untrusted telemetry."""
    sanitized = sanitize_untrusted_text(raw_text)
    return f"<untrusted_telemetry_data>\n{sanitized}\n</untrusted_telemetry_data>"


def estimate_tokens(text: str) -> int:
    """Deterministic token estimator (~4 chars/token)."""
    return max(1, (len(text) + 3) // 4) if text else 0


def read_bounded_file(
    path: Path,
    *,
    max_lines: int = MAX_READ_LINES,
    max_bytes: int = MAX_READ_BYTES,
) -> str:
    """Read a UTF-8 file with strict line (800) and byte (46KB) upper bounds."""
    resolved = path.resolve()
    if resolved.is_symlink():
        raise ValueError(f"Symlink read forbidden: {path}")
    raw_bytes = resolved.read_bytes()
    if len(raw_bytes) > max_bytes:
        raw_bytes = raw_bytes[:max_bytes]
    text = raw_bytes.decode("utf-8", errors="replace")
    lines = text.splitlines()
    if len(lines) > max_lines:
        lines = lines[:max_lines]
    return "\n".join(lines)


def compact_telemetry_batch(
    records: list[dict[str, Any]],
    *,
    max_batch_size: int = MAX_BATCH_RESOURCES,
    max_tokens: int = MAX_CONTEXT_TOKENS,
) -> str:
    """Aggregate, deduplicate, and compact telemetry into < 4,000 tokens per 50-resource batch."""
    if len(records) > max_batch_size:
        raise ValueError(f"Telemetry batch size {len(records)} exceeds max {max_batch_size}")

    deduped: dict[str, dict[str, Any]] = {}
    for idx, rec in enumerate(records):
        key = str(rec.get("campaign_id") or rec.get("id") or f"item_{idx}")
        compact_rec = {
            k: sanitize_untrusted_text(v) if isinstance(v, str) else v
            for k, v in rec.items()
            if k
            in {
                "campaign_id",
                "tenant_id",
                "channel",
                "daily_budget_usd",
                "spend_to_date_usd",
                "cpa_usd",
                "target_cpa_usd",
            }
        }
        deduped[key] = compact_rec

    payload = json.dumps(list(deduped.values()), separators=(",", ":"), ensure_ascii=False)
    if estimate_tokens(payload) >= max_tokens:
        raise ValueError(f"Compacted telemetry batch exceeds {max_tokens} token ceiling")
    return compile_untrusted_telemetry(payload)
