"""T-B-12 — Healthchecks et /info.

3 endpoints publics (jamais auth) :
- ``GET /health`` — liveness probe : retourne 200 si le process tourne.
- ``GET /health/ready`` — readiness probe : 200 ssi tous les sous-systèmes
  critiques répondent (FS writable, SQLite metadata atteignable, espace
  disque suffisant). 503 sinon avec détail.
- ``GET /info`` — métadonnées non-sensibles : version, feature flags,
  versions de schéma DB, dernière maj IP ranges (T-B-07 le remplit).

Aucun de ces endpoints n'expose de données client (logs, sessions, etc.).

T-B-16 : tous les endpoints typés via `response_model` Pydantic.
"""

from __future__ import annotations

import shutil
import sqlite3
from typing import Any

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse, Response

from logs_analyzer import __version__
from logs_analyzer.config import data_dir, get_settings
from logs_analyzer.migrations import current_sqlite_version
from logs_analyzer.observability.metrics import render_latest
from logs_analyzer.schemas import HealthInfo, HealthLiveness, HealthReadiness
from logs_analyzer.services.ip_ranges_service import health_payload as ip_ranges_health
from logs_analyzer.sqlite_util import connect_metadata

router = APIRouter(tags=["meta"])


# Espace disque minimum requis pour considérer le service prêt.
MIN_FREE_DISK_BYTES: int = 1 * 1024 * 1024 * 1024  # 1 GB


@router.get(
    "/health",
    response_model=HealthLiveness,
    summary="Liveness probe",
)
async def health() -> HealthLiveness:
    """Probe minimaliste — confirme juste que le process tourne."""
    return HealthLiveness(version=__version__)


@router.get(
    "/health/ready",
    response_model=HealthReadiness,
    summary="Readiness probe",
)
async def health_ready() -> JSONResponse:
    """Vérifie les dépendances critiques. 200 ssi tout est OK."""
    checks: dict[str, Any] = {}
    failures: list[str] = []

    # 1. data_dir writable
    try:
        d = data_dir()
        probe = d / ".healthcheck"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        checks["data_dir_writable"] = True
    except (OSError, PermissionError) as exc:
        checks["data_dir_writable"] = False
        checks["data_dir_error"] = str(exc)
        failures.append("data_dir_not_writable")

    # 2. Espace disque
    try:
        usage = shutil.disk_usage(str(data_dir()))
        checks["disk_free_bytes"] = usage.free
        checks["disk_free_gb"] = round(usage.free / (1024**3), 2)
        if usage.free < MIN_FREE_DISK_BYTES:
            failures.append("disk_low")
    except OSError as exc:
        checks["disk_free_bytes"] = None
        checks["disk_error"] = str(exc)
        failures.append("disk_check_failed")

    # 3. SQLite metadata atteignable + version
    try:
        conn = connect_metadata()
        try:
            v = current_sqlite_version(conn)
            checks["metadata_db_version"] = v
        finally:
            conn.close()
    except sqlite3.Error as exc:
        checks["metadata_db_error"] = str(exc)
        failures.append("metadata_db_unreachable")

    # 4. Settings sain
    try:
        s = get_settings()
        checks["auth_required"] = s.auth_required
        checks["rate_limit_enabled"] = s.rate_limit_enabled
    except (ValueError, TypeError) as exc:
        checks["settings_error"] = str(exc)
        failures.append("settings_invalid")

    # 5. IP ranges service — non bloquant (informatif)
    try:
        ipr = ip_ranges_health()
        checks["ip_ranges_last_refresh_age_s"] = ipr["last_refresh_age_seconds"]
        checks["ip_ranges_cidr_count"] = sum(ipr["cidr_count_by_operator"].values())
        # Alerte si jamais rafraîchi ou >7j sans refresh (sans fail le ready)
        age = ipr["last_refresh_age_seconds"]
        if age is None:
            checks["ip_ranges_warning"] = "never_refreshed"
        elif age > 7 * 24 * 3600:
            checks["ip_ranges_warning"] = "stale_>7d"
    except (KeyError, ValueError, TypeError) as exc:
        checks["ip_ranges_error"] = str(exc)

    body = HealthReadiness(
        status="ready" if not failures else "not_ready",
        version=__version__,
        checks=checks,
        failures=failures or None,
    )

    return JSONResponse(
        body.model_dump(),
        status_code=(status.HTTP_200_OK if not failures else status.HTTP_503_SERVICE_UNAVAILABLE),
    )


@router.get(
    "/info",
    response_model=HealthInfo,
    summary="Métadonnées service (publiques)",
)
async def info() -> HealthInfo:
    """Métadonnées non-sensibles : version, feature flags, schéma DB."""
    s = get_settings()
    return HealthInfo(
        version=__version__,
        features={
            "auth_required": s.auth_required,
            "rate_limit_enabled": s.rate_limit_enabled,
            "ip_ranges": ip_ranges_health(),
        },
        limits={
            "max_upload_bytes": s.max_upload_bytes,
            "max_decompressed_bytes": s.max_decompressed_bytes,
            "rate_limit_read_per_minute": s.rate_limit_read_per_minute,
            "rate_limit_write_per_minute": s.rate_limit_write_per_minute,
            "rate_limit_upload_per_minute": s.rate_limit_upload_per_minute,
            "fcrdns_max_lookups_per_session": s.fcrdns_max_lookups_per_session,
        },
    )


@router.get(
    "/metrics",
    summary="Métriques Prometheus (text/plain)",
    description=(
        "T-B-21 — exposition Prometheus 0.0.4 text format. "
        "Counters HTTP / ingest / bot / FCrDNS / Celery + histogrammes "
        "durations. Endpoint public (non versionné, ni soumis à auth)."
    ),
    response_class=Response,
)
async def metrics() -> Response:
    body, ct = render_latest()
    return Response(content=body, media_type=ct)
