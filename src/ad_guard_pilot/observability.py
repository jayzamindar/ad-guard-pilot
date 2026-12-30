"""Structured observability, thread-safe metrics, JSONL rotation, and OpenTelemetry teardown."""

from __future__ import annotations

import json
import re
import threading
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from filelock import FileLock
from opentelemetry import metrics as otel_metrics
from opentelemetry import trace as otel_trace
from pydantic import BaseModel, ConfigDict, Field

from ad_guard_pilot.models.telemetry import quantize_usd

DEFAULT_AUDIT_FILE_MAX_BYTES = 50 * 1024 * 1024
DEFAULT_AUDIT_RETENTION_DAYS = 30
DEFAULT_AUDIT_TOTAL_MAX_BYTES = 500 * 1024 * 1024
_TRACEPARENT_RE = re.compile(r"^([0-9a-f]{2})-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})$")


def parse_traceparent(header: str | None) -> tuple[str, str, str] | None:
    """Parse and validate a W3C traceparent header into (trace_id, parent_span_id, trace_flags)."""
    if not header:
        return None
    match = _TRACEPARENT_RE.match(header.strip().lower())
    if match is None:
        return None
    version, trace_id, parent_id, flags = match.groups()
    if version == "ff" or trace_id == "0" * 32 or parent_id == "0" * 16:
        return None
    return trace_id, parent_id, flags


def build_traceparent(*, trace_id: str, span_id: str, sampled: bool = True) -> str:
    """Construct a W3C traceparent header (`00-<trace_id>-<span_id>-<flags>`)."""
    clean_trace = trace_id.strip().lower()
    clean_span = span_id.strip().lower()
    if len(clean_trace) != 32 or clean_trace == "0" * 32:
        raise ValueError("trace_id must be a 32-char non-zero hex string")
    if len(clean_span) != 16 or clean_span == "0" * 16:
        raise ValueError("span_id must be a 16-char non-zero hex string")
    flags = "01" if sampled else "00"
    return f"00-{clean_trace}-{clean_span}-{flags}"


class TelemetryRecord(BaseModel):
    """Immutable structured observability event."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    service: str = "ad-guard-pilot"
    event_name: str = Field(min_length=1, max_length=128)
    tenant_id: str = Field(min_length=1, max_length=64)
    trace_id: str = Field(default="00000000000000000000000000000000", min_length=1, max_length=128)
    session_id: str | None = Field(default=None, max_length=128)
    traceparent: str | None = Field(default=None, max_length=128)
    attributes: dict[str, Any] = Field(default_factory=dict)
    recorded_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class AuditMetricsSnapshot(BaseModel):
    """Immutable point-in-time snapshot of thread-safe audit metrics."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    requests_total: int = Field(ge=0)
    errors_total: int = Field(ge=0)
    batches_processed: int = Field(ge=0)
    audit_events_total: int = Field(ge=0)
    cascade_fallbacks_total: int = Field(ge=0)
    security_violations_total: int = Field(ge=0)
    hitl_approvals_total: int = Field(ge=0)
    tokens_used_total: int = Field(ge=0)
    total_savings_usd: Decimal
    avg_latency_ms: float = Field(ge=0.0)
    p95_latency_ms: float = Field(ge=0.0)


@runtime_checkable
class ShutdownableProvider(Protocol):
    """Protocol for OpenTelemetry TracerProvider / MeterProvider with .shutdown()."""

    def shutdown(self) -> None:
        """Flush and release telemetry provider resources."""


class AuditMetrics:
    """Thread-safe in-memory counters for batches, savings, errors, and Four Golden Signals."""

    def __init__(self, *, max_latency_samples: int = 1000) -> None:
        self._lock = threading.RLock()
        self._max_latency_samples = max(10, max_latency_samples)
        self._requests_total = 0
        self._errors_total = 0
        self._batches_processed = 0
        self._audit_events_total = 0
        self._cascade_fallbacks_total = 0
        self._security_violations_total = 0
        self._hitl_approvals_total = 0
        self._tokens_used_total = 0
        self._total_savings_usd = Decimal("0.00")
        self._latencies_ms: list[float] = []

    def record_request(
        self,
        *,
        latency_ms: float,
        error: bool = False,
        tokens_used: int = 0,
        cascade_fallback: bool = False,
    ) -> None:
        """Record a single request's latency, error flag, token usage, and cascade fallback."""
        safe_latency = max(0.0, float(latency_ms))
        safe_tokens = max(0, int(tokens_used))
        with self._lock:
            self._requests_total += 1
            if error:
                self._errors_total += 1
            if cascade_fallback:
                self._cascade_fallbacks_total += 1
            self._tokens_used_total += safe_tokens
            self._latencies_ms.append(safe_latency)
            if len(self._latencies_ms) > self._max_latency_samples:
                self._latencies_ms.pop(0)

    def record_batch(self, *, savings_usd: Decimal = Decimal("0.00"), events_count: int = 1) -> None:
        """Record a processed telemetry batch and verified savings in strict Decimal."""
        if not isinstance(savings_usd, Decimal) or isinstance(savings_usd, bool):
            raise TypeError(f"Strict Decimal required for savings_usd, got {type(savings_usd).__name__}")
        with self._lock:
            self._batches_processed += 1
            self._total_savings_usd = quantize_usd(self._total_savings_usd + quantize_usd(savings_usd))
            self._audit_events_total += max(0, int(events_count))

    def record_audit_event(self, count: int = 1) -> None:
        """Increment audit event counter."""
        with self._lock:
            self._audit_events_total += max(0, int(count))

    def record_security_violation(self, count: int = 1) -> None:
        """Increment security violation counter (401/HMAC/UNGROUNDED_CITATION)."""
        with self._lock:
            self._security_violations_total += max(0, int(count))

    def record_hitl_approval(self, count: int = 1) -> None:
        """Increment HITL approval counter."""
        with self._lock:
            self._hitl_approvals_total += max(0, int(count))

    def snapshot(self) -> AuditMetricsSnapshot:
        """Return an immutable point-in-time metrics snapshot."""
        with self._lock:
            samples = sorted(self._latencies_ms)
            if samples:
                avg_lat = sum(samples) / len(samples)
                p95_idx = min(len(samples) - 1, max(0, int(0.95 * (len(samples) - 1))))
                p95_lat = samples[p95_idx]
            else:
                avg_lat = 0.0
                p95_lat = 0.0

            return AuditMetricsSnapshot(
                requests_total=self._requests_total,
                errors_total=self._errors_total,
                batches_processed=self._batches_processed,
                audit_events_total=self._audit_events_total,
                cascade_fallbacks_total=self._cascade_fallbacks_total,
                security_violations_total=self._security_violations_total,
                hitl_approvals_total=self._hitl_approvals_total,
                tokens_used_total=self._tokens_used_total,
                total_savings_usd=self._total_savings_usd,
                avg_latency_ms=round(avg_lat, 3),
                p95_latency_ms=round(p95_lat, 3),
            )


class AuditLogExporter:
    """Daily audit-YYYY-MM-DD.jsonl exporter with 50MB/file rotation, 30d retention, and 500MB cap."""

    def __init__(
        self,
        log_dir: Path,
        *,
        max_file_bytes: int = DEFAULT_AUDIT_FILE_MAX_BYTES,
        max_retention_days: int = DEFAULT_AUDIT_RETENTION_DAYS,
        max_total_bytes: int = DEFAULT_AUDIT_TOTAL_MAX_BYTES,
        lock_timeout_sec: float = 10.0,
    ) -> None:
        self.log_dir = log_dir
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.max_file_bytes = max(128, int(max_file_bytes))
        self.max_retention_days = max(1, int(max_retention_days))
        self.max_total_bytes = max(self.max_file_bytes, int(max_total_bytes))
        self._lock_timeout_sec = lock_timeout_sec
        self._thread_lock = threading.RLock()

    def _op_lock(self) -> FileLock:
        return FileLock(str(self.log_dir / ".audit_export.lock"), timeout=self._lock_timeout_sec)

    def _resolve_target_file(self, date_str: str, incoming_bytes: int) -> Path:
        base = self.log_dir / f"audit-{date_str}.jsonl"
        if not base.exists() or (base.stat().st_size + incoming_bytes) <= self.max_file_bytes:
            return base

        seq = 1
        while True:
            rotated = self.log_dir / f"audit-{date_str}.{seq}.jsonl"
            if not rotated.exists() or (rotated.stat().st_size + incoming_bytes) <= self.max_file_bytes:
                return rotated
            seq += 1

    def export_event(
        self,
        *,
        event_name: str,
        tenant_id: str,
        trace_id: str = "00000000000000000000000000000000",
        session_id: str | None = None,
        traceparent: str | None = None,
        attributes: dict[str, Any] | None = None,
        now: datetime | None = None,
    ) -> Path:
        """Append one structured JSONL line with daily rotation and retention pruning."""
        ts = now if now is not None else datetime.now(UTC)
        line = emit_structured_event(
            event_name=event_name,
            tenant_id=tenant_id,
            trace_id=trace_id,
            session_id=session_id,
            traceparent=traceparent,
            attributes=attributes,
        )
        encoded_line = f"{line}\n".encode()
        date_str = ts.strftime("%Y-%m-%d")

        with self._thread_lock, self._op_lock():
            target = self._resolve_target_file(date_str, len(encoded_line))
            with target.open("a", encoding="utf-8") as fh:
                fh.write(f"{line}\n")
            self.enforce_retention(now=ts, _already_locked=True)
            return target

    def enforce_retention(self, *, now: datetime | None = None, _already_locked: bool = False) -> list[Path]:
        """Prune files older than max_retention_days and enforce max_total_bytes cap."""
        ts = now if now is not None else datetime.now(UTC)
        cutoff = ts - timedelta(days=self.max_retention_days)
        removed: list[Path] = []

        def _prune() -> None:
            files = sorted(
                (p for p in self.log_dir.glob("audit-*.jsonl") if p.is_file() and not p.is_symlink()),
                key=lambda p: (p.stat().st_mtime, p.name),
            )
            kept: list[Path] = []
            for path in files:
                file_dt = _parse_audit_file_date(path.name)
                is_expired = file_dt is not None and file_dt < cutoff.replace(hour=0, minute=0, second=0, microsecond=0)
                if is_expired:
                    path.unlink(missing_ok=True)
                    removed.append(path)
                else:
                    kept.append(path)

            total_size = sum(p.stat().st_size for p in kept if p.exists())
            while kept and total_size > self.max_total_bytes:
                oldest = kept.pop(0)
                size = oldest.stat().st_size if oldest.exists() else 0
                oldest.unlink(missing_ok=True)
                removed.append(oldest)
                total_size -= size

        if _already_locked:
            _prune()
        else:
            with self._thread_lock, self._op_lock():
                _prune()
        return removed


def _parse_audit_file_date(filename: str) -> datetime | None:
    if not filename.startswith("audit-") or not filename.endswith(".jsonl"):
        return None
    stem = filename[len("audit-") : -len(".jsonl")]
    date_part = stem.split(".", 1)[0]
    try:
        return datetime.strptime(date_part, "%Y-%m-%d").replace(tzinfo=UTC)
    except ValueError:
        return None


class ObservabilityManager:
    """Unified OpenTelemetry + AuditMetrics + JSONL exporter runtime with explicit .shutdown()."""

    def __init__(
        self,
        *,
        audit_log_dir: Path | None = None,
        service_name: str = "ad-guard-pilot",
        tracer_provider: Any | None = None,
        meter_provider: Any | None = None,
    ) -> None:
        self.service_name = service_name
        self.metrics = AuditMetrics()
        self.exporter = AuditLogExporter(audit_log_dir) if audit_log_dir is not None else None
        self.tracer_provider = tracer_provider if tracer_provider is not None else otel_trace.get_tracer_provider()
        self.meter_provider = meter_provider if meter_provider is not None else otel_metrics.get_meter_provider()
        self.tracer = otel_trace.get_tracer(service_name)
        self.meter = otel_metrics.get_meter(service_name)
        self._request_counter = self.meter.create_counter("ad_guard_requests_total")
        self._error_counter = self.meter.create_counter("ad_guard_errors_total")
        self._shutdown_called = False

    @property
    def is_shutdown(self) -> bool:
        """Return True after .shutdown() has completed."""
        return self._shutdown_called

    def record_operation(
        self,
        *,
        event_name: str,
        tenant_id: str,
        latency_ms: float,
        error: bool = False,
        tokens_used: int = 0,
        cascade_fallback: bool = False,
        session_id: str | None = None,
        traceparent: str | None = None,
        agent_id: str | None = None,
        policy_version_hash: str | None = None,
        cedar_decision: str | None = None,
        selected_tools_count: int | None = None,
        shadow_mode: bool | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> None:
        """Record OTel span/counters, thread-safe metrics, and optional JSONL audit log."""
        start_ns = time.monotonic_ns()
        parsed_tp = parse_traceparent(traceparent)
        resolved_trace_id = parsed_tp[0] if parsed_tp is not None else "00000000000000000000000000000000"

        with self.tracer.start_as_current_span(event_name) as span:
            span.set_attribute("tenant.id", tenant_id)
            span.set_attribute("tenant_id", tenant_id)
            span.set_attribute("ad_guard.latency_ms", latency_ms)
            span.set_attribute("ad_guard.error", error)
            if session_id is not None:
                span.set_attribute("session_id", session_id)
            if traceparent is not None:
                span.set_attribute("traceparent", traceparent)
            if agent_id is not None:
                span.set_attribute("agent_id", agent_id)
            if policy_version_hash is not None:
                span.set_attribute("policy_version_hash", policy_version_hash)
            if cedar_decision is not None:
                span.set_attribute("cedar_decision", cedar_decision)
            if selected_tools_count is not None:
                span.set_attribute("selected_tools_count", selected_tools_count)
            if shadow_mode is not None:
                span.set_attribute("shadow_mode", shadow_mode)

            span_ctx = span.get_span_context()
            if parsed_tp is None and span_ctx is not None and span_ctx.trace_id:
                resolved_trace_id = f"{span_ctx.trace_id:032x}"

            self._request_counter.add(1, {"tenant_id": tenant_id, "event_name": event_name})
            if error:
                self._error_counter.add(1, {"tenant_id": tenant_id, "event_name": event_name})

        self.metrics.record_request(
            latency_ms=latency_ms,
            error=error,
            tokens_used=tokens_used,
            cascade_fallback=cascade_fallback,
        )
        if self.exporter is not None:
            merged_attrs = dict(attributes or {})
            merged_attrs["latency_ms"] = latency_ms
            merged_attrs["recorded_overhead_ns"] = time.monotonic_ns() - start_ns
            if agent_id is not None:
                merged_attrs["agent_id"] = agent_id
            if policy_version_hash is not None:
                merged_attrs["policy_version_hash"] = policy_version_hash
            if cedar_decision is not None:
                merged_attrs["cedar_decision"] = cedar_decision
            if selected_tools_count is not None:
                merged_attrs["selected_tools_count"] = selected_tools_count
            if shadow_mode is not None:
                merged_attrs["shadow_mode"] = shadow_mode
            self.exporter.export_event(
                event_name=event_name,
                tenant_id=tenant_id,
                trace_id=resolved_trace_id,
                session_id=session_id,
                traceparent=traceparent,
                attributes=merged_attrs,
            )

    def shutdown(self) -> None:
        """Explicitly shut down OpenTelemetry TracerProvider and MeterProvider resources."""
        if self._shutdown_called:
            return
        for provider in (self.tracer_provider, self.meter_provider):
            if provider is not None and isinstance(provider, ShutdownableProvider):
                provider.shutdown()
            elif provider is not None and hasattr(provider, "shutdown"):
                provider.shutdown()
        self._shutdown_called = True


def emit_structured_event(
    *,
    event_name: str,
    tenant_id: str,
    trace_id: str = "00000000000000000000000000000000",
    session_id: str | None = None,
    traceparent: str | None = None,
    attributes: dict[str, Any] | None = None,
) -> str:
    """Serialize a structured telemetry event as canonical UTF-8 JSON."""
    record = TelemetryRecord(
        event_name=event_name,
        tenant_id=tenant_id,
        trace_id=trace_id,
        session_id=session_id,
        traceparent=traceparent,
        attributes=attributes or {},
    )
    return json.dumps(record.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
