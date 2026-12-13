"""Phase 6.5 — connecteur Google Analytics 4 (Data API).

Récupère une métrique GA4 ventilée par ``pagePath`` sur une fenêtre de
N jours et l'injecte dans ``url_metrics`` (phase 6.2) : les données
GA4 (sessions, conversions, revenu…) deviennent alors joignables aux
logs et exploitables dans les segments/alertes.

Auth : le même Service Account que GSC (``google_credentials``, scope
``analytics.readonly``), à autoriser dans GA4 Admin > Property Access.
Pas de flow OAuth navigateur.

La couche réseau est isolée dans ``_run_report`` (mockable en test) :
le reste — mapping, validation, écriture — est testé sans dépendance
Google.
"""

from __future__ import annotations

from typing import Any

import structlog

from logs_analyzer.services.google_credentials import (
    SCOPE_GA4,
    GoogleNotAuthorizedError,
    get_credentials,
)
from logs_analyzer.services.url_metrics import ImportResult, import_metric_values

log = structlog.get_logger()

# Métriques GA4 exposées (nom API → nom stocké). Restreint à un ensemble
# utile et sûr ; le nom stocké sert de clé de segment (metric_filter).
GA4_METRICS: dict[str, str] = {
    "sessions": "ga4_sessions",
    "activeUsers": "ga4_active_users",
    "screenPageViews": "ga4_pageviews",
    "conversions": "ga4_conversions",
    "totalRevenue": "ga4_revenue",
    "engagementRate": "ga4_engagement_rate",
    "bounceRate": "ga4_bounce_rate",
}

_MAX_DAYS = 365
_ROW_LIMIT = 100_000


class Ga4Error(ValueError):
    """Paramètres GA4 invalides (mappé en 422 côté API)."""


def _build_service() -> Any:
    from googleapiclient.discovery import build

    creds = get_credentials(SCOPE_GA4)
    return build("analyticsdata", "v1beta", credentials=creds, cache_discovery=False)


def _run_report(property_id: str, ga4_metric: str, days: int) -> dict[str, float]:
    """Appelle GA4 runReport (pagePath × métrique) — seam réseau.

    Retourne ``{page_path: value}``. Isolé pour être mocké en test.
    """
    svc = _build_service()
    try:
        resp = (
            svc.properties()
            .runReport(
                property=property_id,
                body={
                    "dateRanges": [{"startDate": f"{days}daysAgo", "endDate": "today"}],
                    "dimensions": [{"name": "pagePath"}],
                    "metrics": [{"name": ga4_metric}],
                    "limit": _ROW_LIMIT,
                },
            )
            .execute()
        )
    except Exception as exc:
        _raise_for_403(exc, property_id)
        raise

    out: dict[str, float] = {}
    for row in resp.get("rows", []) or []:
        dims = row.get("dimensionValues") or []
        mets = row.get("metricValues") or []
        if not dims or not mets:
            continue
        path = str(dims[0].get("value") or "")
        if not path:
            continue
        try:
            out[path] = float(mets[0].get("value") or 0)
        except (TypeError, ValueError):
            continue
    return out


def _raise_for_403(exc: Exception, property_id: str) -> None:
    status_code: int | None = None
    try:
        from googleapiclient.errors import HttpError

        if isinstance(exc, HttpError):
            status_code = int(exc.resp.status)
    except ImportError:
        pass
    msg = str(exc)
    is_403 = status_code == 403 or (
        status_code is None and ("403" in msg or "permission" in msg.lower())
    )
    if is_403:
        from logs_analyzer.services.google_credentials import get_service_account_email

        sa = get_service_account_email() or "<inconnu>"
        raise GoogleNotAuthorizedError(
            f"Le Service Account {sa} n'a pas accès à la propriété GA4 "
            f"{property_id!r}. Ajoute-le dans GA4 Admin > Property Access "
            f"Management (rôle Viewer). Détail: {msg[:200]}"
        ) from exc


def sync_property(
    session_id: str,
    *,
    property_id: str,
    ga4_metric: str,
    days: int = 28,
) -> ImportResult:
    """Synchronise une métrique GA4 vers ``url_metrics``.

    ``property_id`` : ``properties/123456`` ou ``123456`` (numérique).
    ``ga4_metric`` : clé de ``GA4_METRICS``.
    """
    if ga4_metric not in GA4_METRICS:
        raise Ga4Error(f"unknown GA4 metric {ga4_metric!r}; allowed: {sorted(GA4_METRICS)}")
    if not (1 <= days <= _MAX_DAYS):
        raise Ga4Error(f"days must be in [1, {_MAX_DAYS}]")
    prop = property_id.strip()
    if prop.isdigit():
        prop = f"properties/{prop}"
    if not prop.startswith("properties/") or not prop.removeprefix("properties/").isdigit():
        raise Ga4Error(f"invalid GA4 property id {property_id!r} (expected properties/<num>)")

    values = _run_report(prop, ga4_metric, days)
    if not values:
        raise Ga4Error("GA4 returned no rows for this property/metric/window")

    stored_name = GA4_METRICS[ga4_metric]
    result = import_metric_values(
        session_id,
        stored_name,
        values,
        source_file=f"ga4:{prop}:{ga4_metric}:{days}d",
    )
    log.info(
        "ga4.synced",
        session_id=session_id,
        property_id=prop,
        metric=stored_name,
        urls=result.rows_imported,
    )
    return result
