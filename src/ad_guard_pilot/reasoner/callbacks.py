"""Model callbacks, out-of-band ArtifactService, and session compaction (Tasks 3.14 & 3.15)."""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ad_guard_pilot.rag.retriever import RetrievedChunk
from ad_guard_pilot.reasoner.prompt_compiler import estimate_tokens

DEFAULT_RERANKER_MIN_SCORE = 0.65
DEFAULT_COMPACTION_THRESHOLD_TOKENS = 3000
DEFAULT_MAX_SESSION_TOKENS = 4000

_NUMERIC_CLAIM_RE = re.compile(
    r"(?<![A-Za-z0-9_.])(-)?\$?\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?([kKmM])?(?![A-Za-z0-9_])"
)


class CallbackDecision(BaseModel):
    """Immutable pre- or post-model callback gate result."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    allowed: bool
    quarantined: bool
    reason_code: str | None = None
    detail: str = ""


class ArtifactRef(BaseModel):
    """Immutable reference to an out-of-band stored artifact."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    artifact_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    uri: str = Field(min_length=1)
    version: int = Field(ge=1)
    sha256: str = Field(min_length=64, max_length=64)


def before_model_callback(
    retrieved_chunks: list[RetrievedChunk],
    *,
    min_reranker_score: float = DEFAULT_RERANKER_MIN_SCORE,
) -> CallbackDecision:
    """Enforce pre-generation RAG_INSUFFICIENT_EVIDENCE gate."""
    if not retrieved_chunks:
        return CallbackDecision(
            allowed=False,
            quarantined=True,
            reason_code="RAG_INSUFFICIENT_EVIDENCE",
            detail="Retrieved context is empty; failing closed before LLM generation.",
        )

    for chunk in retrieved_chunks:
        if not chunk.doc_id or not chunk.section or not chunk.chunk_hash:
            return CallbackDecision(
                allowed=False,
                quarantined=True,
                reason_code="RAG_INSUFFICIENT_EVIDENCE",
                detail="Retrieved chunk missing [doc_id:section:chunk_hash] provenance.",
            )

    best_score = max(chunk.reranker_score for chunk in retrieved_chunks)
    if best_score < min_reranker_score:
        return CallbackDecision(
            allowed=False,
            quarantined=True,
            reason_code="RAG_INSUFFICIENT_EVIDENCE",
            detail=f"Max reranker score {best_score:.3f} < {min_reranker_score:.3f} threshold.",
        )

    return CallbackDecision(allowed=True, quarantined=False)


def _extract_normalized_numbers(text: str) -> set[str]:
    """Extract numeric/currency claims (signs, commas, k/M suffixes) as canonical Decimal strings."""
    results: set[str] = set()
    for sign, int_part, frac_part, suffix in _NUMERIC_CLAIM_RE.findall(text):
        num_str = int_part.replace(",", "")
        if frac_part:
            num_str = f"{num_str}.{frac_part}"
        val = Decimal(num_str)
        if sign:
            val = -val
        if suffix:
            mult = Decimal("1000") if suffix.lower() == "k" else Decimal("1000000")
            val *= mult
        formatted = format(val, "f")
        if "." in formatted:
            formatted = formatted.rstrip("0").rstrip(".") or "0"
        results.add(formatted)
    return results


def after_model_callback(
    response_text: str,
    verified_tool_payloads: list[dict[str, Any]],
) -> CallbackDecision:
    """Cross-check numerical claims in model output against verified tool payloads."""
    response_numbers = _extract_normalized_numbers(response_text)
    if not response_numbers:
        return CallbackDecision(allowed=True, quarantined=False)

    payload_text = json.dumps(verified_tool_payloads, sort_keys=True, ensure_ascii=False)
    verified_numbers = _extract_normalized_numbers(payload_text)

    ungrounded = sorted(response_numbers - verified_numbers)
    if ungrounded:
        return CallbackDecision(
            allowed=False,
            quarantined=True,
            reason_code="UNGROUNDED_TOOL_CLAIM",
            detail=f"Unverified numerical claims absent from tool payloads: {', '.join(ungrounded)}",
        )

    return CallbackDecision(allowed=True, quarantined=False)


class ArtifactService:
    """Out-of-band artifact store keeping large payloads out of session state."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir.resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def save_artifact(
        self,
        *,
        tenant_id: str,
        artifact_id: str,
        payload: dict[str, Any],
        version: int = 1,
    ) -> ArtifactRef:
        """Persist artifact JSON out-of-band and return a typed ArtifactRef."""
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", tenant_id):
            raise ValueError(f"Invalid tenant_id for artifact path: {tenant_id}")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", artifact_id):
            raise ValueError(f"Invalid artifact_id for artifact path: {artifact_id}")

        tenant_dir = (self.base_dir / tenant_id).resolve()
        if not tenant_dir.is_relative_to(self.base_dir):
            raise ValueError("Path traversal forbidden in ArtifactService")
        tenant_dir.mkdir(parents=True, exist_ok=True)

        target = (tenant_dir / f"{artifact_id}.v{version}.json").resolve()
        if not target.is_relative_to(tenant_dir) or target.is_symlink():
            raise ValueError("Invalid or symlinked artifact target path")

        serialized = json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False)
        target.write_text(serialized, encoding="utf-8")
        digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
        return ArtifactRef(
            artifact_id=artifact_id,
            tenant_id=tenant_id,
            uri=f"ad://artifacts/{tenant_id}/{artifact_id}.v{version}.json",
            version=version,
            sha256=digest,
        )


def compact_session_history(
    turns: list[dict[str, str]],
    *,
    token_threshold: int = DEFAULT_COMPACTION_THRESHOLD_TOKENS,
    max_tokens: int = DEFAULT_MAX_SESSION_TOKENS,
) -> list[dict[str, str]]:
    """Compact older turns deterministically when history exceeds token_threshold."""
    serialized = json.dumps(turns, ensure_ascii=False)
    if estimate_tokens(serialized) <= token_threshold:
        return list(turns)

    preserved_tail: list[dict[str, str]] = []
    older_turns: list[dict[str, str]] = []
    # Keep last 2 turns verbatim and any explicit tool_receipt turns
    split_idx = max(0, len(turns) - 2)
    for idx, turn in enumerate(turns):
        if idx >= split_idx or turn.get("role") == "tool_receipt":
            preserved_tail.append(turn)
        else:
            older_turns.append(turn)

    summary_snippets = [f"{t.get('role', 'user')}: {t.get('content', '')[:80]}" for t in older_turns]
    summary_text = " | ".join(summary_snippets)
    compacted: list[dict[str, str]] = [
        {"role": "system_summary", "content": f"Compacted {len(older_turns)} prior turns: {summary_text}"},
        *preserved_tail,
    ]

    while estimate_tokens(json.dumps(compacted, ensure_ascii=False)) >= max_tokens and len(compacted) > 2:
        compacted.pop(1)

    # Trim summary text if still over max_tokens
    if estimate_tokens(json.dumps(compacted, ensure_ascii=False)) >= max_tokens:
        allowed_chars = max(64, (max_tokens // 2) * 4)
        compacted[0] = {
            "role": "system_summary",
            "content": compacted[0]["content"][:allowed_chars],
        }

    return compacted
