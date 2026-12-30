"""Hybrid SQLite FTS5 + Vector RRF (k=60) retrieval and NFKC citation verification."""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import re
import sqlite3
import unicodedata
from pathlib import Path

from filelock import FileLock
from pydantic import BaseModel, ConfigDict, Field

from ad_guard_pilot.models.audit import CitationSpan

RRF_K = 60
_FTS5_OPERATOR_RE = re.compile(r"\b(?:NEAR|OR|AND|NOT)\b", re.IGNORECASE)
_FTS5_SPECIAL_RE = re.compile(r'[:\-*"\'\(\)\^\+\[\]\{\}]')


class RetrievedChunk(BaseModel):
    """Immutable retrieved RAG chunk with provenance and RRF score."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    chunk_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    doc_id: str = Field(min_length=1)
    section: str = Field(min_length=1)
    chunk_hash: str = Field(min_length=8)
    canonical_text: str = Field(min_length=1)
    rrf_score: float = Field(ge=0.0)
    reranker_score: float = Field(ge=0.0, le=1.0)


def sanitize_fts5_query(query: str) -> str:
    """Sanitize inbound FTS5 MATCH queries into safe quoted literal tokens."""
    normalized = unicodedata.normalize("NFKC", query)
    without_ops = _FTS5_OPERATOR_RE.sub(" ", normalized)
    cleaned = _FTS5_SPECIAL_RE.sub(" ", without_ops)
    tokens = [tok for tok in cleaned.split() if tok]
    if not tokens:
        return '""'
    return " ".join(f'"{tok}"' for tok in tokens)


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute finite, dimension-checked cosine similarity with zero-norm guard."""
    if not vec_a or len(vec_a) != len(vec_b):
        raise ValueError("Vectors must be non-empty and of equal dimension")
    if not all(math.isfinite(x) for x in vec_a) or not all(math.isfinite(x) for x in vec_b):
        raise ValueError("Vectors must contain only finite floats")

    norm_a = math.sqrt(sum(x * x for x in vec_a))
    norm_b = math.sqrt(sum(y * y for y in vec_b))
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        raise ValueError("Vector L2 norm must be strictly positive (> 1e-12)")

    dot = sum(x * y for x, y in zip(vec_a, vec_b, strict=True))
    return max(-1.0, min(1.0, dot / (norm_a * norm_b)))


def verify_citations(
    citations: list[CitationSpan],
    chunk_texts: dict[str, str],
    *,
    min_reranker_score: float = 0.65,
) -> tuple[bool, str | None]:
    """Verify citation provenance, reranker threshold, and NFKC character offsets."""
    if not citations:
        return False, "RAG_INSUFFICIENT_EVIDENCE"

    for span in citations:
        if span.reranker_score < min_reranker_score:
            return False, "RAG_INSUFFICIENT_EVIDENCE"
        key = f"{span.doc_id}:{span.section}:{span.chunk_hash}"
        canonical_text = chunk_texts.get(key)
        if canonical_text is None:
            return False, "UNGROUNDED_CITATION"
        if span.start_offset < 0 or span.end_offset > len(canonical_text) or span.end_offset <= span.start_offset:
            return False, "UNGROUNDED_CITATION"
        extracted = canonical_text[span.start_offset : span.end_offset]
        if len(extracted.strip()) < 3:
            return False, "UNGROUNDED_CITATION"

    return True, None


class HybridRetriever:
    """SQLite WAL FTS5 + Vector RRF (k=60) retriever with NFKC ingestion normalization."""

    def __init__(self, db_path: Path, *, lock_timeout_sec: float = 10.0) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = FileLock(f"{self.db_path}.lock", timeout=lock_timeout_sec)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, contextlib.closing(self._connect()) as conn, conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS rag_chunks (
                    chunk_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    doc_id TEXT NOT NULL,
                    section TEXT NOT NULL,
                    chunk_hash TEXT NOT NULL,
                    canonical_text TEXT NOT NULL,
                    embedding_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS rag_chunks_fts USING fts5(
                    chunk_id UNINDEXED,
                    tenant_id UNINDEXED,
                    canonical_text
                )
                """
            )

    def ingest_chunk(
        self,
        *,
        tenant_id: str,
        doc_id: str,
        section: str,
        raw_text: str,
        embedding: list[float],
    ) -> str:
        """Normalize text (NFKC) at ingestion time and store lexical + vector index."""
        canonical = unicodedata.normalize("NFKC", raw_text)
        if not canonical.strip():
            raise ValueError("Cannot ingest empty chunk text")
        # Validate embedding finite + non-zero norm at ingestion
        _ = cosine_similarity(embedding, embedding)

        chunk_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
        chunk_id = f"{doc_id}:{section}:{chunk_hash}"
        emb_json = json.dumps(embedding)

        with self._lock, contextlib.closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO rag_chunks
                (chunk_id, tenant_id, doc_id, section, chunk_hash, canonical_text, embedding_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (chunk_id, tenant_id, doc_id, section, chunk_hash, canonical, emb_json),
            )
            conn.execute("DELETE FROM rag_chunks_fts WHERE chunk_id = ?", (chunk_id,))
            conn.execute(
                "INSERT INTO rag_chunks_fts (chunk_id, tenant_id, canonical_text) VALUES (?, ?, ?)",
                (chunk_id, tenant_id, canonical),
            )
        return chunk_id

    def retrieve(
        self,
        *,
        tenant_id: str,
        query: str,
        query_embedding: list[float],
        top_k: int = 5,
    ) -> list[RetrievedChunk]:
        """Fuse FTS5 lexical ranks and vector cosine ranks via RRF (k=60)."""
        _ = cosine_similarity(query_embedding, query_embedding)
        safe_fts_query = sanitize_fts5_query(query)

        with contextlib.closing(self._connect()) as conn:
            fts_rows = conn.execute(
                """
                SELECT chunk_id
                FROM rag_chunks_fts
                WHERE tenant_id = ? AND rag_chunks_fts MATCH ?
                ORDER BY bm25(rag_chunks_fts) ASC
                LIMIT ?
                """,
                (tenant_id, safe_fts_query, top_k * 3),
            ).fetchall()
            all_rows = conn.execute(
                """
                SELECT chunk_id, tenant_id, doc_id, section, chunk_hash, canonical_text, embedding_json
                FROM rag_chunks
                WHERE tenant_id = ?
                """,
                (tenant_id,),
            ).fetchall()

        if not all_rows:
            return []

        fts_ranks: dict[str, int] = {str(row["chunk_id"]): idx + 1 for idx, row in enumerate(fts_rows)}

        vec_scored: list[tuple[str, float]] = []
        row_map: dict[str, sqlite3.Row] = {}
        for row in all_rows:
            cid = str(row["chunk_id"])
            row_map[cid] = row
            emb = json.loads(str(row["embedding_json"]))
            try:
                sim = cosine_similarity(query_embedding, emb)
            except ValueError:
                continue
            vec_scored.append((cid, sim))

        vec_scored.sort(key=lambda item: item[1], reverse=True)
        vec_ranks: dict[str, int] = {cid: idx + 1 for idx, (cid, _) in enumerate(vec_scored)}
        vec_sims: dict[str, float] = dict(vec_scored)

        fused: list[tuple[str, float]] = []
        for cid in row_map:
            score = 0.0
            if cid in fts_ranks:
                score += 1.0 / (RRF_K + fts_ranks[cid])
            if cid in vec_ranks:
                score += 1.0 / (RRF_K + vec_ranks[cid])
            if score > 0.0:
                fused.append((cid, score))

        fused.sort(key=lambda item: item[1], reverse=True)
        results: list[RetrievedChunk] = []
        for cid, rrf_score in fused[:top_k]:
            row = row_map[cid]
            sim = max(0.0, min(1.0, (vec_sims.get(cid, 0.0) + 1.0) / 2.0))
            results.append(
                RetrievedChunk(
                    chunk_id=cid,
                    tenant_id=str(row["tenant_id"]),
                    doc_id=str(row["doc_id"]),
                    section=str(row["section"]),
                    chunk_hash=str(row["chunk_hash"]),
                    canonical_text=str(row["canonical_text"]),
                    rrf_score=rrf_score,
                    reranker_score=sim,
                )
            )
        return results
