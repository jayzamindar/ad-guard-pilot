"""Hybrid FTS5 + Vector RRF retrieval and tenant-scoped semantic cache."""

from __future__ import annotations

from ad_guard_pilot.rag.memory import (
    LONG_TERM_MEMORY_TTL_DAYS,
    MAX_MEMORY_RECALL_TOKENS,
    MAX_MEMORY_RECALL_TOP_K,
    MemoryEntry,
    MemoryService,
)
from ad_guard_pilot.rag.retriever import (
    HybridRetriever,
    RetrievedChunk,
    cosine_similarity,
    sanitize_fts5_query,
    verify_citations,
)
from ad_guard_pilot.rag.semantic_cache import SemanticCacheEntry, TenantSemanticCache

__all__ = [
    "LONG_TERM_MEMORY_TTL_DAYS",
    "MAX_MEMORY_RECALL_TOKENS",
    "MAX_MEMORY_RECALL_TOP_K",
    "HybridRetriever",
    "MemoryEntry",
    "MemoryService",
    "RetrievedChunk",
    "SemanticCacheEntry",
    "TenantSemanticCache",
    "cosine_similarity",
    "sanitize_fts5_query",
    "verify_citations",
]
