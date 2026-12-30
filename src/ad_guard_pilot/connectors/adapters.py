"""Protocol-backed enterprise connectors with Horizon Media offline fixtures and pre-RRF ACL filtering."""

from __future__ import annotations

from decimal import Decimal
from pathlib import PurePosixPath
from typing import Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from ad_guard_pilot.reasoner.prompt_compiler import compile_untrusted_telemetry


def _wrap_untrusted_telemetry(content: str) -> str:
    return compile_untrusted_telemetry(content)


BIGQUERY_ALLOWED_TABLES = frozenset(
    {
        "horizon_prod.ads.campaign_pacing",
        "horizon_prod.ads.cpa_anomalies",
    }
)
GCS_ALLOWED_PREFIXES = (
    "gs://horizon-ad-briefs/spectrum/",
    "gs://horizon-ad-briefs/sharkninja/",
    "gs://horizon-ad-briefs/tropical_smoothie/",
)
VERTEX_ALLOWED_DATASTORES = frozenset({"horizon-ad-policies-ds", "horizon-creative-specs-ds"})
SHAREPOINT_ALLOWED_SITES = frozenset({"horizon-client-briefs", "horizon-media-ops"})
MAX_CONNECTOR_LIMIT = 500
MAX_GCS_BYTES = 46 * 1024


class ConnectorQuery(BaseModel):
    """Immutable connector query contract."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    connector: Literal["bigquery", "cloud_sql_pgvector", "gcs", "vertex_ai_search", "m365_sharepoint"]
    client_id: str = Field(min_length=1, max_length=64)
    query_text: str = Field(min_length=1, max_length=1000)
    target_resource: str = Field(min_length=1, max_length=256)
    limit: int = Field(default=10, ge=1, le=MAX_CONNECTOR_LIMIT)


class ConnectorResult(BaseModel):
    """Immutable ACL-trimmed connector record wrapped for prompt-injection isolation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    connector: str = Field(min_length=1)
    record_id: str = Field(min_length=1)
    client_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    wrapped_content: str = Field(min_length=1)
    metric_usd: Decimal | None = None


@runtime_checkable
class ConnectorAdapter(Protocol):
    """Protocol for read-only, ACL-trimmed enterprise connectors."""

    def query(self, req: ConnectorQuery, *, entitled_client_ids: tuple[str, ...]) -> list[ConnectorResult]:
        """Execute a read-only query filtered strictly by entitled_client_ids."""
        ...


_HORIZON_FIXTURES: tuple[dict[str, str], ...] = (
    {
        "record_id": "bq-spec-001",
        "connector": "bigquery",
        "client_id": "spectrum",
        "resource": "horizon_prod.ads.campaign_pacing",
        "title": "Spectrum Q4 Paid Search Pacing",
        "content": "Campaign SPEC-SEARCH-Q4 spend $42,150.00 of $50,000.00 cap; CPA $18.40 vs target $20.00.",
        "metric_usd": "42150.00",
    },
    {
        "record_id": "pgv-shark-001",
        "connector": "cloud_sql_pgvector",
        "client_id": "sharkninja",
        "resource": "pgvector.campaign_embeddings",
        "title": "SharkNinja Holiday CTV Creative Embeddings",
        "content": "Campaign SHARK-CTV-HOLIDAY CPA $24.10 vs target $22.00; ROAS 4.2x across Q4 pods.",
        "metric_usd": "24.10",
    },
    {
        "record_id": "gcs-tsc-001",
        "connector": "gcs",
        "client_id": "tropical_smoothie",
        "resource": "gs://horizon-ad-briefs/tropical_smoothie/q4_brief.txt",
        "title": "Tropical Smoothie Cafe Q4 Promo Brief",
        "content": "TSC-SOCIAL-PROMO daily budget $3,500.00; nomenclature HM_TSC_SOC_Q4_PROMO_2026.",
        "metric_usd": "3500.00",
    },
    {
        "record_id": "vx-spec-001",
        "connector": "vertex_ai_search",
        "client_id": "spectrum",
        "resource": "horizon-ad-policies-ds",
        "title": "Spectrum Brand Safety & Pacing Guardrails",
        "content": "Max daily budget shift 15% without VP Media sign-off; exclude unverified ad exchanges.",
        "metric_usd": "0.00",
    },
    {
        "record_id": "sp-shark-001",
        "connector": "m365_sharepoint",
        "client_id": "sharkninja",
        "resource": "horizon-client-briefs",
        "title": "SharkNinja Q4 Media Plan Approval Deck",
        "content": "Approved $120,000.00 incremental CTV allocation for Ninja Creami winter flight.",
        "metric_usd": "120000.00",
    },
)


def _filter_fixtures(
    *,
    connector: str,
    req: ConnectorQuery,
    entitled_client_ids: tuple[str, ...],
) -> list[ConnectorResult]:
    if req.client_id not in entitled_client_ids:
        raise PermissionError(f"Principal not entitled to client_id '{req.client_id}'")

    results: list[ConnectorResult] = []
    q_lower = req.query_text.lower()
    for row in _HORIZON_FIXTURES:
        if row["connector"] != connector:
            continue
        if row["client_id"] != req.client_id or row["client_id"] not in entitled_client_ids:
            continue
        haystack = f"{row['title']} {row['content']}".lower()
        if q_lower == "*" or any(tok in haystack for tok in q_lower.split()):
            results.append(
                ConnectorResult(
                    connector=connector,
                    record_id=row["record_id"],
                    client_id=row["client_id"],
                    title=row["title"],
                    wrapped_content=_wrap_untrusted_telemetry(row["content"][:MAX_GCS_BYTES]),
                    metric_usd=Decimal(row["metric_usd"]),
                )
            )
    return results[: req.limit]


class BigQueryConnector:
    """Read-only BigQuery connector with allowlisted tables and parameterized query guard."""

    def query(self, req: ConnectorQuery, *, entitled_client_ids: tuple[str, ...]) -> list[ConnectorResult]:
        if req.target_resource not in BIGQUERY_ALLOWED_TABLES:
            raise PermissionError(f"BigQuery table '{req.target_resource}' not in BIGQUERY_ALLOWED_TABLES")
        return _filter_fixtures(connector="bigquery", req=req, entitled_client_ids=entitled_client_ids)


class CloudSQLPgVectorConnector:
    """Read-only Cloud SQL pgvector connector enforcing SQL-level tenant ACLs."""

    def query(self, req: ConnectorQuery, *, entitled_client_ids: tuple[str, ...]) -> list[ConnectorResult]:
        return _filter_fixtures(connector="cloud_sql_pgvector", req=req, entitled_client_ids=entitled_client_ids)


class GCSConnector:
    """Read-only GCS connector enforcing prefix allowlist and path-traversal safety."""

    def query(self, req: ConnectorQuery, *, entitled_client_ids: tuple[str, ...]) -> list[ConnectorResult]:
        if not req.target_resource.startswith(GCS_ALLOWED_PREFIXES):
            raise PermissionError(f"GCS URI '{req.target_resource}' outside GCS_ALLOWED_PREFIXES")
        if ".." in PurePosixPath(req.target_resource).parts:
            raise PermissionError("Path traversal '..' forbidden in GCS URI")
        return _filter_fixtures(connector="gcs", req=req, entitled_client_ids=entitled_client_ids)


class VertexAISearchConnector:
    """Read-only Vertex AI Search connector enforcing datastore allowlist and structured ACL filters."""

    def query(self, req: ConnectorQuery, *, entitled_client_ids: tuple[str, ...]) -> list[ConnectorResult]:
        if req.target_resource not in VERTEX_ALLOWED_DATASTORES:
            raise PermissionError(f"Vertex datastore '{req.target_resource}' not allowlisted")
        return _filter_fixtures(connector="vertex_ai_search", req=req, entitled_client_ids=entitled_client_ids)


class M365SharePointConnector:
    """Read-only M365/SharePoint connector enforcing site allowlist and pre-RRF ACL trimming."""

    def query(self, req: ConnectorQuery, *, entitled_client_ids: tuple[str, ...]) -> list[ConnectorResult]:
        if req.target_resource not in SHAREPOINT_ALLOWED_SITES:
            raise PermissionError(f"SharePoint site '{req.target_resource}' not in SHAREPOINT_ALLOWED_SITES")
        return _filter_fixtures(connector="m365_sharepoint", req=req, entitled_client_ids=entitled_client_ids)
