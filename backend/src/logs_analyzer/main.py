"""FastAPI app — point d'entrée du service logs-analyzer.

L'app est construite via la factory `create_app()`. Aucune instance
module-level n'est exposée pour éviter les effets de bord à l'import
(initialisation des settings, cache, fixtures de tests). Uvicorn est
lancé avec `--factory logs_analyzer.main:create_app`.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from logs_analyzer import __version__, audit, metadata
from logs_analyzer.api._errors import install_error_handlers
from logs_analyzer.api._openapi import set_security_scheme
from logs_analyzer.api.ai_bots import router as ai_bots_router
from logs_analyzer.api.alerts import router as alerts_router
from logs_analyzer.api.annotations import router as annotations_router
from logs_analyzer.api.auth import router as auth_router
from logs_analyzer.api.crawlobserver import (
    remote_router as crawlobserver_remote_router,
)
from logs_analyzer.api.crawlobserver import (
    router as crawlobserver_router,
)
from logs_analyzer.api.dashboards import (
    public_router as dashboards_public_router,
)
from logs_analyzer.api.dashboards import (
    router as dashboards_router,
)
from logs_analyzer.api.debug import router as debug_router
from logs_analyzer.api.export_schedules import router as export_schedules_router
from logs_analyzer.api.gsc import router as gsc_router
from logs_analyzer.api.health import router as health_router
from logs_analyzer.api.ingest_preview import router as ingest_preview_router
from logs_analyzer.api.insights import router as insights_router
from logs_analyzer.api.jobs import router as jobs_router
from logs_analyzer.api.log_manager import router as log_manager_router
from logs_analyzer.api.log_sources import router as log_sources_router
from logs_analyzer.api.projects import api_keys_router as api_keys_router_v
from logs_analyzer.api.projects import router as projects_router
from logs_analyzer.api.schedules import router as schedules_router
from logs_analyzer.api.segments import router as segments_router
from logs_analyzer.api.sessions import router as sessions_router
from logs_analyzer.api.sql_console import router as sql_console_router
from logs_analyzer.api.uploads_resumable import router as uploads_resumable_router
from logs_analyzer.api.url_metrics import router as url_metrics_router
from logs_analyzer.api.views import router as views_router
from logs_analyzer.api.webhooks import router as webhooks_router
from logs_analyzer.config import Settings, get_settings
from logs_analyzer.middleware.access_log import AccessLogMiddleware
from logs_analyzer.middleware.auth import ApiKeyMiddleware
from logs_analyzer.middleware.deprecation import DeprecationMiddleware
from logs_analyzer.middleware.metrics_mw import MetricsMiddleware
from logs_analyzer.middleware.rate_limit import RateLimitMiddleware
from logs_analyzer.middleware.request_id import RequestIdMiddleware
from logs_analyzer.sqlite_util import connect_metadata


def _configure_logging(level: str = "INFO", fmt: str = "console") -> None:
    """T-B-20 — configure structlog (console en dev, JSON en prod).

    `fmt` ∈ {"console", "json"}. JSON : 1 ligne JSON par log, parsable
    par Loki/Datadog/Filebeat. Console : sortie colorée pour humain.

    Tous les processors :
      - merge_contextvars (request_id + tout binding via bind_contextvars)
      - TimeStamper iso
      - add_log_level
      - StackInfoRenderer + format_exc_info pour les exceptions
    """
    logging.basicConfig(level=level)
    renderer: structlog.types.Processor = (
        structlog.processors.JSONRenderer() if fmt == "json" else structlog.dev.ConsoleRenderer()
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.stdlib.add_log_level,
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            renderer,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Init/shutdown hooks pour l'app.

    Init :
    - migrations SQLite metadata (sessions + audit_log)
    - démarrage du service IP ranges (cache disque + cron 6h)
    Shutdown : arrête proprement la task périodique IP ranges.
    T-B-10 ajoutera la connexion Celery.
    """
    from logs_analyzer.services.ip_ranges_service import get_service

    metadata.init_db()
    audit.init_audit_db()
    # T-B-35 / T-B-38 — applique les migrations metadata "operationnelles"
    # (schedules + session_views) sur la meme DB SQLite metadata.
    from logs_analyzer.migrations_meta import apply_meta_migrations

    _meta_conn = connect_metadata()
    try:
        apply_meta_migrations(_meta_conn)
    finally:
        _meta_conn.close()
    service = get_service()
    await service.start()
    try:
        yield
    finally:
        await service.stop()


def _metadata_db_has_credentials() -> bool:
    """True si la metadata DB contient déjà des credentials utilisables :
    users actifs (``auth_users``) ou clés API projet (``api_keys``).
    DB absente ou tables pas encore migrées → False (fresh install)."""
    import sqlite3

    from logs_analyzer.config import metadata_db_path

    path = metadata_db_path()
    if not path.exists():
        return False
    try:
        conn = connect_metadata(path)
    except sqlite3.Error:
        return False
    try:
        for probe in (
            "SELECT COUNT(*) FROM auth_users WHERE enabled = 1",
            "SELECT COUNT(*) FROM api_keys",
        ):
            try:
                row = conn.execute(probe).fetchone()
            except sqlite3.Error:
                continue
            if row and int(row[0]) > 0:
                return True
    finally:
        conn.close()
    return False


def _validate_auth_config(settings: Settings) -> None:
    """Fail-fast au démarrage (audit P0.1) : ``AUTH_REQUIRED=true`` sans
    aucun moyen d'authentification donnait une stack qui boote puis renvoie
    503 au login et 401 partout — indiagnosticable depuis le frontend. On
    refuse de démarrer avec un message actionnable à la place.

    Trois chemins rendent l'instance utilisable :
    - ``JWT_SECRET`` (login UI via admin env ou users ``auth_users``) ;
    - ``API_KEYS`` statiques (accès machine) ;
    - credentials déjà présents en DB (users actifs ou clés API projet).
    """
    if not settings.auth_required:
        return
    has_jwt = bool(settings.jwt_secret)
    has_static_keys = bool(settings.api_keys)
    if not has_jwt and not has_static_keys and not _metadata_db_has_credentials():
        raise RuntimeError(
            "AUTH_REQUIRED=true mais aucun moyen d'authentification n'est "
            "disponible (ni JWT_SECRET, ni API_KEYS, ni credentials en DB). "
            "Fournir JWT_SECRET + ADMIN_EMAIL + ADMIN_PASSWORD_ARGON2 pour "
            "le login UI, ou API_KEYS pour un accès machine. Générer un "
            "secret : python -c 'import secrets; "
            "print(secrets.token_urlsafe(48))' ; hasher le mot de passe : "
            "python -m logs_analyzer.services.auth_service hash <password>."
        )
    log_ = logging.getLogger("logs_analyzer")
    if not has_jwt:
        # API keys seules : légal (déploiement headless), mais l'UI de
        # login sera inutilisable — on le dit explicitement.
        log_.warning(
            "AUTH_REQUIRED=true sans JWT_SECRET : seul l'accès X-API-Key "
            "fonctionnera, le login frontend renverra 503."
        )
    elif (
        not (settings.admin_email and settings.admin_password_argon2)
        and not _metadata_db_has_credentials()
    ):
        log_.warning(
            "JWT_SECRET configuré mais ni ADMIN_EMAIL/ADMIN_PASSWORD_ARGON2 "
            "ni user en DB : aucun login ne peut aboutir tant qu'un user "
            "n'est pas créé."
        )


def create_app() -> FastAPI:
    settings = get_settings()
    _configure_logging(settings.log_level, settings.log_format)
    _validate_auth_config(settings)

    app = FastAPI(
        title="Logs Analyzer",
        description=(
            "Service standalone d'analyse de logs SEO. Inspiration "
            "Botify / OnCrawl. Upload des logs, identification des bots "
            "(Googlebot + 30+ bots IA), analytics SEO.\n\n"
            "## Versioning\n"
            "- `/api/v1/...` : forme canonique stable.\n"
            "- `/api/...` : alias legacy avec headers `Deprecation: true` "
            "et `Sunset: 2027-04-01` — retrait Phase 4.\n\n"
            "## Authentification\n"
            "Si `AUTH_REQUIRED=true`, toute route hors `/health`, `/info`, "
            "`/metrics`, `/docs`, `/openapi.json` exige un header "
            "`X-API-Key` listé dans `api_keys`.\n\n"
            "## Errors\n"
            "Toutes les erreurs ≥ 400 sont rendues au format "
            "`ErrorResponse{code,message,detail,request_id,timestamp}` "
            "(cf. `components.schemas.ErrorResponse`)."
        ),
        version=__version__,
        lifespan=lifespan,
        contact={
            "name": "logs-analyzer",
            "url": "https://github.com/sarabderrahmane/logs-analyzer-oss",
        },
        license_info={"name": "AGPL-3.0", "identifier": "AGPL-3.0"},
        openapi_tags=[
            {
                "name": "meta",
                "description": (
                    "Healthchecks, readiness probes, info publique, métriques Prometheus."
                ),
            },
            {
                "name": "sessions",
                "description": (
                    "CRUD des sessions de logs, upload, et tous les "
                    "endpoints analytics scopés à une session."
                ),
            },
            {
                "name": "jobs",
                "description": (
                    "Suivi des tasks Celery (ingest pour l'instant). "
                    "Consultation snapshot + SSE temps réel."
                ),
            },
        ],
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Ordre : RequestId (extérieur, attache un ID dès l'entrée) →
    # RateLimit → ApiKey → app. Les middlewares FastAPI exécutent en
    # ordre inverse de l'ajout, donc on ajoute en commençant par les
    # plus internes.
    # Ordre d'enrobage (du plus interne au plus externe) :
    #   ApiKey → RateLimit → Deprecation → Metrics → AccessLog → RequestId
    # MetricsMiddleware doit être à l'intérieur d'AccessLog/RequestId mais
    # à l'extérieur des autres pour observer la durée totale (y compris
    # 401/429 produits par auth/rate_limit). Il s'appuie sur
    # `request.scope["route"]` qui est posé par le routeur FastAPI au
    # moment du dispatch.
    app.add_middleware(ApiKeyMiddleware)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(DeprecationMiddleware)
    app.add_middleware(MetricsMiddleware)
    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(RequestIdMiddleware)

    install_error_handlers(app)

    # T-B-17 — health/info restent à la racine (jamais versionnés).
    app.include_router(health_router)
    # T-B-17 — API métier doublement montée :
    #   /api/v1/...  : forme canonique (Phase 1+)
    #   /api/...     : alias legacy avec headers Deprecation+Sunset
    #                  ajoutés par DeprecationMiddleware (sera retiré en
    #                  Phase 4, cf. SUNSET_DATE).
    for prefix in ("/api/v1", "/api"):
        app.include_router(auth_router, prefix=prefix)
        app.include_router(jobs_router, prefix=prefix)
        app.include_router(sessions_router, prefix=prefix)
        app.include_router(segments_router, prefix=prefix)
        app.include_router(uploads_resumable_router, prefix=prefix)
        app.include_router(url_metrics_router, prefix=prefix)
        app.include_router(views_router, prefix=prefix)
        app.include_router(sql_console_router, prefix=prefix)
        app.include_router(schedules_router, prefix=prefix)
        app.include_router(export_schedules_router, prefix=prefix)
        app.include_router(ai_bots_router, prefix=prefix)
        app.include_router(insights_router, prefix=prefix)
        app.include_router(annotations_router, prefix=prefix)
        app.include_router(projects_router, prefix=prefix)
        app.include_router(api_keys_router_v, prefix=prefix)
        app.include_router(debug_router, prefix=prefix)
        app.include_router(webhooks_router, prefix=prefix)
        app.include_router(crawlobserver_router, prefix=prefix)
        app.include_router(crawlobserver_remote_router, prefix=prefix)
        app.include_router(ingest_preview_router, prefix=prefix)
        app.include_router(log_manager_router, prefix=prefix)
        app.include_router(log_sources_router, prefix=prefix)
        app.include_router(gsc_router, prefix=prefix)
        app.include_router(alerts_router, prefix=prefix)
        app.include_router(dashboards_router, prefix=prefix)
        app.include_router(dashboards_public_router, prefix=prefix)

    # T-B-26 — APIKeyHeader documenté dans /openapi.json (Swagger Authorize).
    set_security_scheme(app)

    # Phase 4.6 — tracing OpenTelemetry (no-op si otel_enabled=False ou libs
    # absentes). Après le montage des routers pour instrumenter toutes les
    # routes.
    from logs_analyzer.observability.otel import setup_tracing

    setup_tracing(app)

    return app
