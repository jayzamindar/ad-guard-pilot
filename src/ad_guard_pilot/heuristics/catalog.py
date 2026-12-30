"""Reference benchmark catalog loader with fail-closed CatalogNotFoundError."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ad_guard_pilot.models.telemetry import StrictDecimal, quantize_usd


class CatalogNotFoundError(RuntimeError):
    """Raised when config/ad_benchmarks.json is missing, unreadable, or invalid."""


class ChannelBenchmark(BaseModel):
    """Immutable channel benchmark entry."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    channel: str = Field(min_length=1, max_length=64)
    max_cpa_usd: StrictDecimal
    min_roas: StrictDecimal
    default_micro_shift_pct: StrictDecimal


def load_reference_catalog(catalog_path: Path = Path("config/ad_benchmarks.json")) -> dict[str, ChannelBenchmark]:
    """Load and validate channel benchmarks; raise CatalogNotFoundError on any failure."""
    resolved = catalog_path.resolve()
    if resolved.is_symlink() or not resolved.is_file():
        raise CatalogNotFoundError(f"Reference catalog missing or symlinked: {catalog_path}")

    try:
        raw_text = resolved.read_text(encoding="utf-8")
        decoded = json.loads(raw_text)
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogNotFoundError(f"Failed to read/parse reference catalog: {exc}") from exc

    if not isinstance(decoded, dict) or not decoded:
        raise CatalogNotFoundError("Reference catalog must be a non-empty JSON object")

    catalog: dict[str, ChannelBenchmark] = {}
    try:
        for channel_key, entry in decoded.items():
            if not isinstance(entry, dict):
                raise CatalogNotFoundError(f"Invalid benchmark entry for {channel_key}")
            normalized_entry = {
                "channel": str(entry.get("channel", channel_key)),
                "max_cpa_usd": quantize_usd(StrictDecimal(str(entry["max_cpa_usd"]))),
                "min_roas": quantize_usd(StrictDecimal(str(entry["min_roas"]))),
                "default_micro_shift_pct": quantize_usd(StrictDecimal(str(entry["default_micro_shift_pct"]))),
            }
            catalog[str(channel_key)] = ChannelBenchmark.model_validate(normalized_entry)
    except (KeyError, TypeError, ValueError, ValidationError) as exc:
        raise CatalogNotFoundError(f"Reference catalog schema validation failed: {exc}") from exc

    return catalog
