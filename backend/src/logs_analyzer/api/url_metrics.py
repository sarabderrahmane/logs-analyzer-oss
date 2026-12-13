"""Phase 6.2 étape 1 — API des métriques externes par URL.

- ``POST   /sessions/{id}/metrics/import`` : CSV « url + colonnes »
  (multipart), typage number/text détecté, remplacement par nom de
  métrique ;
- ``GET    /sessions/{id}/metrics``        : catalogue ;
- ``DELETE /sessions/{id}/metrics/{name}`` : suppression.

Les données atterrissent dans la table ``url_metrics`` de la DuckDB de
session : immédiatement joignables à ``log_hits`` via ``url_full_hash``
dans le SQL explorer. L'exploitation dans les segments/l'explorateur
visuel est l'étape 2.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from logs_analyzer import audit, metadata
from logs_analyzer.api._dependencies import validated_session_id
from logs_analyzer.api._openapi import responses_404_422
from logs_analyzer.api._rbac import require_role
from logs_analyzer.schemas.url_metrics import (
    UrlMetricDefRead,
    UrlMetricsImportResult,
)
from logs_analyzer.services import url_metrics as svc

router = APIRouter(
    prefix="/sessions",
    tags=["sessions"],
    responses=responses_404_422,
)

_MAX_CSV_BYTES = 50 * 1024 * 1024


def _ensure_session(session_id: str) -> None:
    if metadata.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")


@router.post(
    "/{session_id}/metrics/import",
    response_model=UrlMetricsImportResult,
    status_code=201,
    dependencies=[Depends(require_role("editor", "admin"))],
    summary=(
        "Phase 6.2 — importe un CSV de métriques par URL (marge, position, "
        "conversions…). Ré-importer une métrique du même nom la remplace."
    ),
)
async def import_url_metrics(
    file: UploadFile = File(...),
    session_id: str = Depends(validated_session_id),
) -> UrlMetricsImportResult:
    _ensure_session(session_id)
    content = await file.read(_MAX_CSV_BYTES + 1)
    if len(content) > _MAX_CSV_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"CSV > {_MAX_CSV_BYTES // (1024 * 1024)} MB",
        )
    try:
        result = svc.import_csv(session_id, content, source_file=file.filename or None)
    except svc.UrlMetricsImportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    audit.record(
        action="session.metrics_import",
        target_type="session",
        target_id=session_id,
        payload={
            "file_name": file.filename,
            "metrics": [d.metric for d in result.metrics],
            "rows_imported": result.rows_imported,
            "rows_skipped": result.rows_skipped,
        },
    )
    return UrlMetricsImportResult(
        metrics=[UrlMetricDefRead(**d.__dict__) for d in result.metrics],
        rows_imported=result.rows_imported,
        rows_skipped=result.rows_skipped,
    )


@router.get(
    "/{session_id}/metrics",
    response_model=list[UrlMetricDefRead],
    summary="Phase 6.2 — catalogue des métriques externes importées.",
)
async def list_url_metrics(
    session_id: str = Depends(validated_session_id),
) -> list[UrlMetricDefRead]:
    _ensure_session(session_id)
    return [UrlMetricDefRead(**row) for row in svc.list_metrics(session_id)]


class Ga4SyncRequest(BaseModel):
    """Body de POST /sessions/{id}/metrics/ga4-sync."""

    property_id: str = Field(..., min_length=1, max_length=64)
    metric: str = Field(..., min_length=1, max_length=64)
    days: int = Field(default=28, ge=1, le=365)


@router.get(
    "/metrics/ga4/metrics",
    response_model=dict[str, str],
    summary="Phase 6.5 — métriques GA4 disponibles (nom API → nom stocké).",
)
async def list_ga4_metrics() -> dict[str, str]:
    from logs_analyzer.services.ga4_sync import GA4_METRICS

    return GA4_METRICS


@router.post(
    "/{session_id}/metrics/ga4-sync",
    response_model=UrlMetricsImportResult,
    status_code=201,
    dependencies=[Depends(require_role("editor", "admin"))],
    summary=(
        "Phase 6.5 — synchronise une métrique GA4 (par pagePath) vers "
        "url_metrics. Le Service Account doit être Viewer sur la propriété."
    ),
)
async def ga4_sync(
    body: Ga4SyncRequest,
    session_id: str = Depends(validated_session_id),
) -> UrlMetricsImportResult:
    _ensure_session(session_id)
    from logs_analyzer.services.ga4_sync import Ga4Error, sync_property
    from logs_analyzer.services.google_credentials import (
        GoogleNotAuthorizedError,
        GoogleNotConfiguredError,
    )
    from logs_analyzer.services.url_metrics import UrlMetricsImportError

    try:
        result = sync_property(
            session_id,
            property_id=body.property_id,
            ga4_metric=body.metric,
            days=body.days,
        )
    except (Ga4Error, UrlMetricsImportError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except GoogleNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except GoogleNotAuthorizedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    audit.record(
        action="session.metrics_ga4_sync",
        target_type="session",
        target_id=session_id,
        payload={
            "property_id": body.property_id,
            "metric": body.metric,
            "days": body.days,
            "urls": result.rows_imported,
        },
    )
    return UrlMetricsImportResult(
        metrics=[UrlMetricDefRead(**d.__dict__) for d in result.metrics],
        rows_imported=result.rows_imported,
        rows_skipped=result.rows_skipped,
    )


class MatomoSyncRequest(BaseModel):
    """Body de POST /sessions/{id}/metrics/matomo-sync."""

    base_url: str = Field(..., min_length=1, max_length=300)
    token_auth: str = Field(..., min_length=1, max_length=200)
    site_id: str = Field(..., min_length=1, max_length=16)
    metric: str = Field(..., min_length=1, max_length=64)
    days: int = Field(default=28, ge=1, le=365)


@router.get(
    "/metrics/matomo/metrics",
    response_model=dict[str, str],
    summary="Phase 6.5 — métriques Matomo disponibles (nom API → nom stocké).",
)
async def list_matomo_metrics() -> dict[str, str]:
    from logs_analyzer.services.matomo_sync import MATOMO_METRICS

    return MATOMO_METRICS


@router.post(
    "/{session_id}/metrics/matomo-sync",
    response_model=UrlMetricsImportResult,
    status_code=201,
    dependencies=[Depends(require_role("editor", "admin"))],
    summary=(
        "Phase 6.5 — synchronise une métrique Matomo (par URL de page) vers "
        "url_metrics. base_url + token_auth + idSite fournis par l'utilisateur."
    ),
)
async def matomo_sync(
    body: MatomoSyncRequest,
    session_id: str = Depends(validated_session_id),
) -> UrlMetricsImportResult:
    _ensure_session(session_id)
    from logs_analyzer.services.matomo_sync import MatomoError, sync
    from logs_analyzer.services.url_metrics import UrlMetricsImportError

    try:
        result = sync(
            session_id,
            base_url=body.base_url,
            token_auth=body.token_auth,
            site_id=body.site_id,
            matomo_metric=body.metric,
            days=body.days,
        )
    except (MatomoError, UrlMetricsImportError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    audit.record(
        action="session.metrics_matomo_sync",
        target_type="session",
        target_id=session_id,
        # Le token_auth n'est jamais journalisé.
        payload={
            "site_id": body.site_id,
            "metric": body.metric,
            "days": body.days,
            "urls": result.rows_imported,
        },
    )
    return UrlMetricsImportResult(
        metrics=[UrlMetricDefRead(**d.__dict__) for d in result.metrics],
        rows_imported=result.rows_imported,
        rows_skipped=result.rows_skipped,
    )


class SplunkSyncRequest(BaseModel):
    """Body de POST /sessions/{id}/metrics/splunk-sync."""

    base_url: str = Field(..., min_length=1, max_length=300)
    token: str = Field(..., min_length=1, max_length=4096)
    search: str = Field(..., min_length=1, max_length=4096)
    url_field: str = Field(default="url", min_length=1, max_length=128)
    value_field: str = Field(..., min_length=1, max_length=128)
    metric_name: str = Field(..., min_length=1, max_length=64)
    days: int = Field(default=28, ge=1, le=365)


@router.post(
    "/{session_id}/metrics/splunk-sync",
    response_model=UrlMetricsImportResult,
    status_code=201,
    dependencies=[Depends(require_role("editor", "admin"))],
    summary=(
        "Phase 6.5 — exécute une recherche Splunk (SPL) produisant "
        "(url, valeur) et l'importe dans url_metrics. base_url + token + SPL "
        "fournis par l'utilisateur."
    ),
)
async def splunk_sync(
    body: SplunkSyncRequest,
    session_id: str = Depends(validated_session_id),
) -> UrlMetricsImportResult:
    _ensure_session(session_id)
    from logs_analyzer.services.splunk_sync import SplunkError, sync
    from logs_analyzer.services.url_metrics import UrlMetricsImportError

    try:
        result = sync(
            session_id,
            base_url=body.base_url,
            token=body.token,
            search=body.search,
            url_field=body.url_field,
            value_field=body.value_field,
            metric_name=body.metric_name,
            days=body.days,
        )
    except (SplunkError, UrlMetricsImportError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    audit.record(
        action="session.metrics_splunk_sync",
        target_type="session",
        target_id=session_id,
        # Ni le token ni la recherche ne sont journalisés.
        payload={
            "metric_name": body.metric_name,
            "days": body.days,
            "urls": result.rows_imported,
        },
    )
    return UrlMetricsImportResult(
        metrics=[UrlMetricDefRead(**d.__dict__) for d in result.metrics],
        rows_imported=result.rows_imported,
        rows_skipped=result.rows_skipped,
    )


class BigQuerySyncRequest(BaseModel):
    """Body de POST /sessions/{id}/metrics/bigquery-sync."""

    project_id: str = Field(..., min_length=1, max_length=128)
    query: str = Field(..., min_length=1, max_length=8192)
    url_column: str = Field(default="url", min_length=1, max_length=128)
    value_column: str = Field(..., min_length=1, max_length=128)
    metric_name: str = Field(..., min_length=1, max_length=64)


@router.post(
    "/{session_id}/metrics/bigquery-sync",
    response_model=UrlMetricsImportResult,
    status_code=201,
    dependencies=[Depends(require_role("editor", "admin"))],
    summary=(
        "Phase 6.5 — exécute une requête BigQuery renvoyant (url, valeur) et "
        "l'importe dans url_metrics. Le Service Account doit être Data Viewer "
        "+ Job User sur le projet."
    ),
)
async def bigquery_sync(
    body: BigQuerySyncRequest,
    session_id: str = Depends(validated_session_id),
) -> UrlMetricsImportResult:
    _ensure_session(session_id)
    from logs_analyzer.services.bigquery_sync import BigQueryError, sync
    from logs_analyzer.services.google_credentials import (
        GoogleNotAuthorizedError,
        GoogleNotConfiguredError,
    )
    from logs_analyzer.services.url_metrics import UrlMetricsImportError

    try:
        result = sync(
            session_id,
            project_id=body.project_id,
            query=body.query,
            url_column=body.url_column,
            value_column=body.value_column,
            metric_name=body.metric_name,
        )
    except (BigQueryError, UrlMetricsImportError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except GoogleNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except GoogleNotAuthorizedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    audit.record(
        action="session.metrics_bigquery_sync",
        target_type="session",
        target_id=session_id,
        # La requête SQL n'est pas journalisée.
        payload={
            "project_id": body.project_id,
            "metric_name": body.metric_name,
            "urls": result.rows_imported,
        },
    )
    return UrlMetricsImportResult(
        metrics=[UrlMetricDefRead(**d.__dict__) for d in result.metrics],
        rows_imported=result.rows_imported,
        rows_skipped=result.rows_skipped,
    )


@router.delete(
    "/{session_id}/metrics/{metric}",
    status_code=204,
    dependencies=[Depends(require_role("editor", "admin"))],
    summary="Phase 6.2 — supprime une métrique externe (lignes + catalogue).",
)
async def delete_url_metric(
    metric: str,
    session_id: str = Depends(validated_session_id),
) -> None:
    _ensure_session(session_id)
    if not svc.delete_metric(session_id, metric):
        raise HTTPException(status_code=404, detail=f"metric not found: {metric}")
    audit.record(
        action="session.metrics_delete",
        target_type="session",
        target_id=session_id,
        payload={"metric": metric},
    )
