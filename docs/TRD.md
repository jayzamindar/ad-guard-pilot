# Technical Requirements Document (`docs/TRD.md`)

**Project:** Ad Guard Pilot (`ad-guard-pilot`) | **Governance Standard:** `v1.9.4`

---

## 1. Runtime, Contracts & Serialization
- **Python 3.13+:** Strict typing (`mypy src/`), `datetime.now(timezone.utc)` (zero `datetime.utcnow()`), explicit `encoding="utf-8"` on all I/O.
- **Pydantic v2 Contracts:** `ConfigDict(extra="forbid", frozen=True)` across all ADK `InvocationContext`/`ToolContext` schemas, MCP payloads, and A2A envelopes.
- **Canonical `Decimal` & JSON HMAC-SHA256:** Financial amounts use `Decimal` (`strict=True`, zero `float`), serialized with fixed-scale `.quantize(Decimal("0.01"))` (banning `Decimal.normalize()`), stored as `TEXT` in SQLite WAL, and signed via canonical JSON HMAC-SHA256 (`<= 300s` TTL, `current_time >= expires_at` rejection, `hmac.compare_digest()`).

## 2. Canonical `ActionType` Enum & Risk Matrix
| `ActionType` | Risk Tier | HITL Required | Deterministic Guardrail |
|---|---|---|---|
| `READ_CAMPAIGN_PACING` | `1` (Green) | No | Parameterized BigQuery `SELECT` (`LIMIT <= 500`, `maximum_bytes_billed` cap) |
| `VALIDATE_BRIEF_NOMENCLATURE` | `1` (Green) | No | Pure-Python regex/DMA taxonomy check (`INVALID_NOMENCLATURE` on fail) |
| `ANALYZE_CPA_ANOMALY` | `1` (Green) | No | Read-only anomaly detection + `after_model_callback` grounding |
| `REBALANCE_MICRO_BUDGET` | `2` (Yellow) | No | `<= $2,500` & `<= $5,000/24h` velocity cap; `idempotency_key`; `Decimal` zero-drift |
| `PROPOSE_BUDGET_SHIFT` | `3` (Red) | **Yes** | `> $2,500` or `> $5,000/24h` → `hitl_checkpoints` CAS + SoD (`/v1/plans/{plan_id}/resume`) |
| `EXECUTE_MEDIA_BUY` | `4` (Red) | **Yes** | A2A activation (`hop_count <= 5`) + LIFO Saga compensator + `decision_ledger` |
| `QUARANTINE_CAMPAIGN_ACTION` | `5` (Quarantine) | Escalate | Fail-closed on invalid enum, ungrounded claim, brand-safety, or cross-tenant breach |

## 3. Transport, Payload & Memory NFRs
- **Body & Token Ceilings:** `10MB` (`10,485,760` bytes) streaming body cap (`HTTP 413` / JSON-RPC `-32600`); `8192` max output tokens; `MAX_SESSION_TOKEN_BUDGET=500_000`; `DAILY_API_COST_LIMIT_USD=10.00`.
- **Memory & Concurrency:** `2048MB` container ceiling (`1750MB` RAM watchdog, POSIX `RLIMIT_DATA` + RSS); SQLite WAL (`PRAGMA journal_mode=WAL;`) with MVCC lock-free reads, per-op `filelock.FileLock` writes via `asyncio.to_thread()`, and `PRAGMA wal_checkpoint(TRUNCATE);` on `SIGTERM` (`SSE_DRAIN_TIMEOUT_SEC=15`).
- **Gateway Split (`Q4=B`):** `read-gateway` (`mode=ro`, zero write creds) vs. `ops-gateway` (Cedar `ALLOW`, JIT creds, `pii_token_vault`, Saga/A2A execution), deployable as a single `2048MB` container or split Cloud Run / K8s / Vertex Agent Engine services.
