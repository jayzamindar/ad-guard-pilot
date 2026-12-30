"""Canonical JSON HMAC-SHA256 signing, anti-replay, and idempotency (Task 4.8)."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from ad_guard_pilot.models.plans import MAX_PLAN_TTL_SECONDS, RemediationPlan


def _format_fixed_decimals(obj: Any) -> Any:
    """Recursively serialize Decimals with fixed .quantize(0.01) strings (banning normalize())."""
    if isinstance(obj, Decimal):
        return str(obj.quantize(Decimal("0.01")))
    if isinstance(obj, dict):
        return {str(k): _format_fixed_decimals(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_format_fixed_decimals(item) for item in obj]
    return obj


def canonical_plan_bytes(plan: RemediationPlan) -> bytes:
    """Serialize a RemediationPlan into strict canonical UTF-8 JSON bytes excluding signature."""
    raw = plan.model_dump(mode="json", exclude={"signature"})
    raw["delta_amount_usd"] = str(plan.delta_amount_usd.quantize(Decimal("0.01")))
    raw["total_budget_cap_usd"] = str(plan.total_budget_cap_usd.quantize(Decimal("0.01")))
    formatted = _format_fixed_decimals(raw)
    return json.dumps(formatted, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def compute_plan_digest(plan: RemediationPlan) -> str:
    """Compute SHA-256 hex digest over canonical plan JSON."""
    return hashlib.sha256(canonical_plan_bytes(plan)).hexdigest()


def sign_plan(plan: RemediationPlan, secret: str, *, key_id: str = "primary") -> RemediationPlan:
    """Sign a RemediationPlan with canonical HMAC-SHA256."""
    if not secret:
        raise ValueError("Signing secret must be non-empty")
    unsigned = plan.model_copy(update={"hmac_key_id": key_id, "signature": None})
    payload = canonical_plan_bytes(unsigned)
    sig = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return unsigned.model_copy(update={"signature": sig})


def verify_plan_signature(
    plan: RemediationPlan,
    secrets: tuple[str, ...],
    *,
    now: datetime | None = None,
) -> tuple[bool, str | None]:
    """Verify anti-replay TTL (<= 300s) and constant-time HMAC-SHA256 signature."""
    if not plan.signature:
        return False, "MISSING_SIGNATURE"

    current_time = now or datetime.now(UTC)
    if current_time >= plan.expires_at:
        return False, "EXPIRED_PLAN"

    ttl = (plan.expires_at - plan.issued_at).total_seconds()
    if ttl <= 0 or ttl > MAX_PLAN_TTL_SECONDS:
        return False, "INVALID_PLAN_TTL"

    payload = canonical_plan_bytes(plan)
    for secret in secrets:
        if not secret:
            continue
        expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
        if hmac.compare_digest(plan.signature, expected):
            return True, None

    return False, "INVALID_SIGNATURE"


def verify_plan_with_rotation(
    plan: RemediationPlan,
    *,
    primary_secret: str,
    previous_secret: str | None = None,
    now: datetime | None = None,
) -> tuple[bool, str | None]:
    """Verify a signed plan against primary and optional PLAN_SIGNING_SECRET_PREVIOUS."""
    secrets = (primary_secret, previous_secret) if previous_secret else (primary_secret,)
    return verify_plan_signature(plan, secrets, now=now)


class IdempotencyCache:
    """In-memory TTL-bounded idempotency deduplication cache for signed plans."""

    def __init__(self) -> None:
        self._plans: dict[str, RemediationPlan] = {}

    def get(self, idempotency_key: str, *, now: datetime | None = None) -> RemediationPlan | None:
        """Return existing non-expired signed plan for idempotency_key, if present."""
        existing = self._plans.get(idempotency_key)
        if existing is None:
            return None
        current_time = now or datetime.now(UTC)
        if current_time >= existing.expires_at:
            self._plans.pop(idempotency_key, None)
            return None
        return existing

    def put(self, plan: RemediationPlan) -> None:
        """Store signed plan keyed by idempotency_key."""
        self._plans[plan.idempotency_key] = plan
