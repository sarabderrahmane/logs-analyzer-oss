"""Router /api/sessions — CRUD + upload + analytics.

T-B-09 : tous les path params `session_id` passent par
``validated_session_id`` (rejette non-UUID en 422 avant d'atteindre
le filesystem).

T-B-10 : `POST /upload` ne fait plus l'ingest inline. Il écrit le
fichier en staging area puis dispatche une task Celery et retourne
202 + `job_id` (le client polle `/api/jobs/{job_id}`).

T-B-16 : tous les endpoints ont un `response_model` Pydantic typé.
"""

from __future__ import annotations

import asyncio
import uuid
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path as PathLib
from typing import Annotated, Any

import structlog
from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Path,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from logs_analyzer import aggregator, aggregator_viz, audit, jobs, metadata
from logs_analyzer.api._compare import compute_deltas, parse_period_params
from logs_analyzer.api._dependencies import principal_has_scope, validated_session_id
from logs_analyzer.api._export import (
    EXPORT_MEDIA_TYPES,
    ExportFormat,
    export_format_from_request,
    export_response,
)
from logs_analyzer.api._filters import (
    UrlFilters,
    build_host_clause,
    build_log_hits_clause,
    build_url_clause,
    parse_metric_filter,
    url_filters_query,
    validate_regex_filter,
)
from logs_analyzer.api._openapi import (
    responses_404_409_422,
)
from logs_analyzer.api._pagination import (
    PaginationParams,
    SortQueryParam,
    pagination,
    parse_sort,
)
from logs_analyzer.api._rbac import require_role
from logs_analyzer.api._segment_resolve import (
    named_bool,
    named_int,
    named_segment_params,
)
from logs_analyzer.api._validators import (
    BotFamilyParam,
    MinDaysParam,
    MinHitsParam,
    OptionalBotFamilyParam,
)
from logs_analyzer.config import export_jobs_dir, get_settings, upload_staging_dir
from logs_analyzer.middleware.auth import request_principal
from logs_analyzer.schemas import (
    BotFamilyStat,
    CoverageReport,
    CrawlFrequencyDistribution,
    DashboardSummary,
    DiscoveryReport,
    EnrichRequest,
    EnrichResult,
    ExportJobAccepted,
    HitsByTemplateRow,
    MobileFirstRatio,
    OrphanRow,
    Page,
    SampleHitRow,
    SegmentSummary,
    SessionCreate,
    SessionDeleted,
    SessionPatch,
    SessionRead,
    SitemapCoverage,
    SitemapIngestRequest,
    SitemapIngestResult,
    SitemapLagRow,
    StaleRow,
    StatsSummary,
    StatusCodeDistribution,
    StatusTimelinePoint,
    TimelinePoint,
    TopUrlRow,
    TtfbByBotRow,
    UploadAccepted,
    WasteBreakdown,
)
from logs_analyzer.schemas.analytics import WasteBreakdown as _WasteSchema
from logs_analyzer.schemas.botify_ext import (
    ActivePageRow,
    CacheByFamilyRow,
    CacheHitsResponse,
    CacheTimelinePoint,
    DepthFrequencyResponse,
    DepthFrequencyRow,
    DesindexRiskRow,
    DiffResponse,
    DiffRow,
    HeatmapCell,
    UrlParamPatternRow,
)
from logs_analyzer.schemas.viz import (
    BotByTemplateHeatmap,
    CrawlByBotTimeline,
    CrawlRatioByTemplateResponse,
    DaysSinceCrawlHistogram,
    DiscoveryFunnel,
    MobileDesktopByTemplate,
    PageHealthScores,
    StatusCodeMatrix,
)
from logs_analyzer.services import analytics_cache
from logs_analyzer.services.auto_crawl import trigger_for_session as _auto_crawl_trigger
from logs_analyzer.services.export_jobs import (
    ExportJobSpec,
    ExportResource,
    enqueue_export_job,
    read_export_spec,
)
from logs_analyzer.services.reports import render_markdown_report
from logs_analyzer.services.sitemap_service import (
    SitemapError,
    fetch_sitemap,
    parse_sitemap_bytes,
)
from logs_analyzer.storage import (
    db_drop,
    db_exists,
    enrich_with_pages,
    replace_sitemap_urls,
)
from logs_analyzer.tasks.export_task import export_task
from logs_analyzer.tasks.ingest_task import ingest_task

_log = structlog.get_logger()

# Set module-level pour garder une ref forte sur les fire-and-forget tasks
# (asyncio.create_task ne retient pas la task en Py 3.12+).
_BACKGROUND_TASKS: set[asyncio.Task[Any]] = set()

router = APIRouter(
    prefix="/sessions",
    tags=["sessions"],
    # T-B-26 — réponses ErrorResponse standards documentées au niveau
    # router : 404 (session/job introuvable), 409 (session pas encore
    # processed pour les endpoints analytics), 422 (validation des
    # paramètres). Les endpoints CRUD n'ont pas de 409 mais OpenAPI
    # tolère la sur-documentation.
    responses=responses_404_409_422,
)


# ============================================================================
# CRUD
# ============================================================================


@router.post(
    "",
    response_model=SessionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crée une session",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def create_session(request: Request, payload: SessionCreate) -> SessionRead:
    principal = request_principal(request)
    if not principal_has_scope(principal, "session:write"):
        raise HTTPException(status_code=403, detail="missing scope: session:write")
    project_id = (
        str(principal["project_id"])
        if principal and principal.get("kind") == "project_api_key" and principal.get("project_id")
        else None
    )
    s = metadata.create_session(
        label=payload.label,
        site_url=payload.site_url,
        project_id=project_id,
    )
    audit.record(
        action="session.create",
        target_type="session",
        target_id=s.id,
        payload={"label": payload.label, "site_url": payload.site_url},
    )
    return SessionRead(**metadata.session_to_dict(s))


_SESSIONS_SORT_WHITELIST = {"created_at", "updated_at", "label", "status"}


@router.get(
    "",
    response_model=Page[SessionRead],
    summary="Liste les sessions (paginées, tri par défaut created_at:desc)",
)
async def list_sessions(
    request: Request,
    page_params: PaginationParams = Depends(pagination),
    sort: SortQueryParam = None,
) -> Page[SessionRead]:
    # T-B-18 — sort whitelisté + Page[T]. Le module metadata expose
    # déjà list_sessions(limit, offset) ; le sort sera porté en SQL au
    # prochain refactor de metadata (le default created_at:desc est
    # déjà appliqué par list_sessions, donc no-op si sort par défaut).
    parse_sort(
        sort,
        whitelist=_SESSIONS_SORT_WHITELIST,
        default_field="created_at",
        default_dir="desc",
    )
    principal = request_principal(request)
    if not principal_has_scope(principal, "session:read"):
        raise HTTPException(status_code=403, detail="missing scope: session:read")
    project_id = (
        str(principal["project_id"])
        if principal and principal.get("kind") == "project_api_key" and principal.get("project_id")
        else None
    )
    # Phase 4.3 étape 1 — un JWT non-admin membre de projets ne liste que
    # les sessions de ses projets (None = non restreint, compat MVP).
    member_project_ids = (
        principal.get("project_ids") if principal and principal.get("kind") == "jwt" else None
    )
    items = [
        SessionRead(**metadata.session_to_dict(s))
        for s in metadata.list_sessions(
            limit=page_params.limit,
            offset=page_params.offset,
            project_id=project_id,
            project_ids=member_project_ids,
        )
    ]
    total = metadata.count_sessions(project_id=project_id, project_ids=member_project_ids)
    return Page[SessionRead].build(
        items=items,
        total=total,
        page=page_params.page,
        per_page=page_params.per_page,
    )


@router.get(
    "/{session_id}",
    response_model=SessionRead,
    summary="Détail d'une session",
)
async def get_session(
    session_id: str = Depends(validated_session_id),
) -> SessionRead:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")
    return SessionRead(**metadata.session_to_dict(s))


@router.patch(
    "/{session_id}",
    response_model=SessionRead,
    summary="Met à jour partiellement une session (label, site_url)",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def patch_session(
    payload: SessionPatch,
    session_id: str = Depends(validated_session_id),
) -> SessionRead:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")
    updates = payload.model_dump(exclude_unset=True)
    if updates:
        metadata.update_session(session_id, **updates)
        audit.record(
            action="session.patch",
            target_type="session",
            target_id=session_id,
            payload=updates,
        )
    refreshed = metadata.get_session(session_id)
    assert refreshed is not None
    return SessionRead(**metadata.session_to_dict(refreshed))


@router.delete(
    "/{session_id}",
    response_model=SessionDeleted,
    summary="Supprime session + DuckDB",
    # T-B-50 — destruction de données : restreint aux JWT ``role=admin``.
    # Les API-keys statiques restent admin-equivalent (scopes={"*"}). Les
    # JWT viewer/editor reçoivent 403. En mode ``AUTH_REQUIRED=false``
    # (dev/tests) la dépendance bypasse, comportement inchangé.
    dependencies=[Depends(require_role("admin"))],
)
async def delete_session(
    session_id: str = Depends(validated_session_id),
) -> SessionDeleted:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")
    db_drop(session_id)
    metadata.delete_session(session_id)
    audit.record(
        action="session.delete",
        target_type="session",
        target_id=session_id,
        payload={"label": s.label, "site_url": s.site_url},
    )
    return SessionDeleted(session_id=session_id)


# ============================================================================
# Upload
# ============================================================================

# Rejet des formats binaires évidents (médias / exécutables / docs).
# Les archives (.zip / .rar) sont acceptées : la task d'ingest extrait
# les fichiers de logs avant parsing. Partagé avec l'upload résumable
# (api/uploads_resumable.py, phase 5.3).
DENIED_UPLOAD_EXTS = {
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".mp3",
    ".mp4",
    ".mov",
    ".avi",
    ".webm",
    ".exe",
    ".dll",
    ".so",
    ".dmg",
}


@router.post(
    "/{session_id}/upload",
    response_model=UploadAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload un fichier de logs (Apache, Nginx, JSON, gzip ok)",
    description=(
        "T-B-10 : la requête écrit le fichier sur disque puis pousse une "
        "task Celery `ingest_task`. Retourne **202 Accepted** + `job_id`. "
        "Le client polle `GET /api/jobs/{job_id}` (ou utilise SSE "
        "`/api/jobs/{job_id}/stream`) jusqu'à `state` ∈ `{done, failed}`."
    ),
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def upload_logs(
    file: UploadFile = File(...),
    mode: str = Query(
        default="append",
        pattern=r"^(replace|append|dedup)$",
        description=(
            "Mode d'ingestion (T-B-34). `replace` purge les hits avant insert, "
            "`append` ajoute sans dedup, `dedup` insere uniquement les "
            "signatures inconnues (anti-join SHA-256 tronquee 128 bits)."
        ),
    ),
    timezone: str | None = Query(
        default=None,
        max_length=64,
        description=(
            "Phase 5.2 — fuseau applique aux lignes SANS offset : nom IANA "
            "(Europe/Paris) ou offset ISO (+02:00). Defaut : "
            "DEFAULT_LOG_TIMEZONE du serveur."
        ),
    ),
    response_time_unit: str | None = Query(
        default=None,
        pattern=r"^(auto|s|ms|us)$",
        description=(
            "Phase 5.2 — unite du champ temps de reponse Apache/Nginx. "
            "Defaut : APACHE_RESPONSE_TIME_UNIT du serveur (auto)."
        ),
    ),
    session_id: str = Depends(validated_session_id),
) -> UploadAccepted:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")

    if timezone is not None:
        from logs_analyzer.parsers import resolve_timezone

        try:
            resolve_timezone(timezone)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    settings = get_settings()
    file_name = file.filename or "logs"
    suffix = PathLib(file_name).suffix

    if suffix.lower() in DENIED_UPLOAD_EXTS:
        raise HTTPException(
            status_code=415,
            detail=(
                f"Le format {suffix!r} n'est pas supporte. "
                "Uploadez des logs bruts (Apache/Nginx/JSON-lines), "
                "compresses .gz, ou une archive .zip/.rar."
            ),
        )

    # Écriture en staging area partagée avec le worker Celery (volume Docker).
    staging = upload_staging_dir()
    job_uuid = uuid.uuid4()
    staged_path = staging / f"{session_id}_{job_uuid}{suffix}"

    session_upload_used = metadata.session_uploaded_bytes(session_id)
    project_upload_used = metadata.project_uploaded_bytes(s.project_id) if s.project_id else 0
    size = 0
    try:
        with staged_path.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > settings.max_upload_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"upload > {settings.max_upload_bytes // (1024 * 1024)} MB",
                    )
                if (
                    settings.max_session_upload_bytes
                    and session_upload_used + size > settings.max_session_upload_bytes
                ):
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            "session upload quota exceeded "
                            f"({session_upload_used + size} > "
                            f"{settings.max_session_upload_bytes} bytes)"
                        ),
                    )
                if (
                    settings.max_project_upload_bytes
                    and s.project_id
                    and project_upload_used + size > settings.max_project_upload_bytes
                ):
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            "project upload quota exceeded "
                            f"({project_upload_used + size} > "
                            f"{settings.max_project_upload_bytes} bytes)"
                        ),
                    )
                out.write(chunk)
    except HTTPException:
        staged_path.unlink(missing_ok=True)
        raise
    except OSError as exc:
        staged_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"cannot write upload: {exc}") from exc

    # Crée le Job + dispatch Celery
    try:
        session_uploaded_bytes, project_uploaded_bytes = metadata.reserve_session_upload_bytes(
            session_id,
            size,
            max_session_upload_bytes=settings.max_session_upload_bytes,
            max_project_upload_bytes=settings.max_project_upload_bytes,
        )
    except metadata.UploadQuotaExceeded as exc:
        staged_path.unlink(missing_ok=True)
        raise HTTPException(status_code=413, detail=str(exc)) from exc

    job = jobs.create_job(
        session_id=session_id,
        kind="ingest",
        file_name=file_name,
        file_path=str(staged_path),
    )
    metadata.update_session(session_id, status="processing", file_name=file_name)
    # En CELERY_TASK_ALWAYS_EAGER (dev sans Redis), task_eager_propagates=True
    # ferait remonter une erreur d'ingest comme un 500 sur l'upload — alors
    # qu'en prod (worker separe) le client poll /jobs/{id} et y voit le
    # state=failed avec la traceback. On harmonise les 2 modes : peu importe
    # le format ou contenu du fichier, on retourne toujours 202 + job_id, et
    # ``ingest_task`` enregistre l'erreur dans la table ``jobs`` pour le poll.
    with suppress(Exception):
        ingest_task.delay(
            job.id,
            mode=mode,
            timezone_override=timezone,
            response_time_unit=response_time_unit,
        )

    # Phase 1 — auto-trigger CrawlObserver au 1er upload de la session
    # uniquement (pas re-declenche pour les fichiers suivants d'un upload
    # multi-fichiers). Fire-and-forget : un echec n'impacte pas l'ingest.
    if s.crawlobserver_session_id is None and s.crawlobserver_status != "triggered":
        with suppress(RuntimeError):
            # Garder une ref forte : asyncio ne retient pas les tasks (Py 3.12+),
            # le GC peut sinon tuer la coro avant exécution.
            task = asyncio.create_task(_safe_auto_crawl(session_id))
            _BACKGROUND_TASKS.add(task)
            task.add_done_callback(_BACKGROUND_TASKS.discard)

    audit.record(
        action="session.upload",
        target_type="session",
        target_id=session_id,
        payload={
            "file_name": file_name,
            "size_bytes": size,
            "session_uploaded_bytes": session_uploaded_bytes,
            "project_uploaded_bytes": project_uploaded_bytes,
            "job_id": job.id,
        },
    )

    return UploadAccepted(
        job_id=job.id,
        session_id=session_id,
        file_name=file_name,
        size_bytes=size,
        poll_url=f"/api/jobs/{job.id}",
        stream_url=f"/api/jobs/{job.id}/stream",
    )


async def _safe_auto_crawl(session_id: str) -> None:
    """Wrapper qui swallow toutes les exceptions du trigger auto-crawl.

    Lance le crawl CrawlObserver en fire-and-forget — ne doit JAMAIS
    casser le flow d'upload, peu importe l'erreur (CrawlObserver down,
    DB lock, etc.).
    """
    try:
        await _auto_crawl_trigger(session_id)
    except Exception as exc:
        _log.warning(
            "auto_crawl.unexpected_error",
            session_id=session_id,
            error=str(exc),
        )


@router.post(
    "/{session_id}/auto-crawl",
    summary="Phase 1 — re-declenche manuellement le crawl CrawlObserver auto",
    description=(
        "Si le crawl auto a echoue ou n'a pas ete declenche, ce endpoint "
        "permet de le (re)lancer manuellement. Met a jour "
        "``crawlobserver_session_id`` + ``crawlobserver_status`` sur la "
        "session."
    ),
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def trigger_auto_crawl(
    session_id: str = Depends(validated_session_id),
) -> dict[str, Any]:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")
    data = await _auto_crawl_trigger(session_id)
    if data is None:
        # Le trigger a logue l'erreur ; on relit l'etat pour informer le client.
        refreshed = metadata.get_session(session_id)
        return {
            "triggered": False,
            "crawlobserver_status": refreshed.crawlobserver_status if refreshed else None,
        }
    return {
        "triggered": True,
        "remote_session_id": data.get("session_id"),
        "remote_status": data.get("status"),
    }


@router.post(
    "/{session_id}/enrich",
    response_model=EnrichResult,
    summary="Enrichi les hits avec les métadonnées de pages (template, indexable…)",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def enrich(
    payload: EnrichRequest,
    session_id: str = Depends(validated_session_id),
) -> EnrichResult:
    if not db_exists(session_id):
        raise HTTPException(status_code=404, detail="session has no data")
    n = enrich_with_pages(session_id, payload.pages)
    audit.record(
        action="session.enrich",
        target_type="session",
        target_id=session_id,
        payload={"pages_count": len(payload.pages), "enriched": n},
    )
    return EnrichResult(enriched=n)


# ============================================================================
# Analytics
# ============================================================================


def _ensure_processed(session_id: str) -> None:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")
    if s.status != "processed":
        raise HTTPException(
            status_code=409,
            detail=f"session status = '{s.status}' (upload requis)",
        )


def validated_export_job_id(
    job_id: str = Path(
        ...,
        min_length=36,
        max_length=36,
        pattern=(
            r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}"
            r"-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
        ),
    ),
) -> str:
    try:
        return str(uuid.UUID(job_id))
    except (ValueError, AttributeError) as exc:
        raise HTTPException(status_code=422, detail="job_id must be a valid UUID") from exc


def _dispatch_export_or_fail(job_id: str) -> None:
    """Dispatch un export job vers Celery, sinon marque-le failed et lève 503.

    Avant : ``with suppress(Exception): export_task.delay(...)`` rendait
    l'API silencieusement défaillante quand le broker Redis était down — le
    client recevait 202 Accepted et le job restait queued éternellement.
    Maintenant on lève 503 et on persiste l'erreur sur le job pour la review
    via le panneau d'historique.
    """
    try:
        export_task.delay(job_id)
    except Exception as exc:
        _log.exception("export.dispatch_failed", job_id=job_id, error=str(exc))
        with suppress(Exception):
            jobs.update_job(
                job_id,
                state="failed",
                error=f"dispatch failed: {type(exc).__name__}",
            )
        raise HTTPException(
            status_code=503,
            detail=(
                "export queue unavailable (Celery/Redis broker unreachable) — job marked as failed"
            ),
        ) from exc


def _get_session_export_job(session_id: str, job_id: str) -> jobs.Job:
    job = jobs.get_job(job_id)
    if job is None or job.kind != "export" or job.session_id != session_id:
        raise HTTPException(status_code=404, detail=f"export job not found: {job_id}")
    return job


def _export_artifact_path(job: jobs.Job) -> PathLib | None:
    if not job.file_path:
        return None
    root = export_jobs_dir().resolve()
    path = PathLib(job.file_path).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=f"export file not found: {job.id}") from exc
    return path


@dataclass(frozen=True)
class SegmentFilters:
    """Query params communs aux vues segmentables."""

    status_min: int | None = None
    status_max: int | None = None
    template: str | None = None
    template_glob: str | None = None
    template_regex: str | None = None
    indexable: bool | None = None
    # Phase 6.1 étape 2 — bot_family porté par un segment nommé
    # (?segment_id=). Le param Query ``bot_family`` propre à chaque
    # endpoint garde la priorité dans _segment_clause.
    bot_family: str | None = None
    # Phase 6.2 étape 2 — filtre sur une métrique externe (url_metrics),
    # expression « nom op valeur » (marge>=50, categorie=peinture).
    metric_filter: str | None = None


def segment_filters_query(
    status_min: Annotated[int | None, Query(ge=100, le=599)] = None,
    status_max: Annotated[int | None, Query(ge=100, le=599)] = None,
    template: Annotated[str | None, Query(max_length=200)] = None,
    template_glob: Annotated[str | None, Query(max_length=200)] = None,
    template_regex: Annotated[str | None, Query(max_length=500)] = None,
    indexable: bool | None = None,
    metric_filter: Annotated[
        str | None,
        Query(
            max_length=300,
            description=(
                "Phase 6.2 — filtre sur une métrique externe importée "
                "(table url_metrics) : « nom op valeur », op parmi "
                ">= <= != > < = ~ (contient). Ex. marge>=50, "
                "categorie=peinture. S'applique aux URLs possédant la "
                "métrique."
            ),
        ),
    ] = None,
    named: Annotated[dict[str, str] | None, Depends(named_segment_params)] = None,
) -> SegmentFilters:
    # Phase 6.1 étape 2 — ?segment_id= : les params du segment nommé
    # servent de défauts, les params explicites gardent la priorité
    # (même règle que url_filters_query, résolution partagée via le
    # cache de dépendances FastAPI).
    named_bot_family: str | None = None
    if named:
        status_min = status_min if status_min is not None else named_int(named, "status_min")
        status_max = status_max if status_max is not None else named_int(named, "status_max")
        template = template if template is not None else named.get("template")
        template_glob = template_glob if template_glob is not None else named.get("template_glob")
        template_regex = (
            template_regex if template_regex is not None else named.get("template_regex")
        )
        indexable = indexable if indexable is not None else named_bool(named, "indexable")
        metric_filter = metric_filter if metric_filter is not None else named.get("metric_filter")
        named_bot_family = named.get("bot_family")
    if metric_filter is not None:
        # Validation à la construction : une expression invalide doit
        # produire un 422 immédiat, pas une erreur SQL différée.
        parse_metric_filter(metric_filter)
    return SegmentFilters(
        status_min=status_min,
        status_max=status_max,
        template=template,
        template_glob=template_glob,
        template_regex=template_regex,
        indexable=indexable,
        bot_family=named_bot_family,
        metric_filter=metric_filter,
    )


def _segment_clause(
    filters: UrlFilters,
    *,
    segment: SegmentFilters | None = None,
    bot_family: str | None = None,
    status_min: int | None = None,
    status_max: int | None = None,
    template: str | None = None,
    template_glob: str | None = None,
    template_regex: str | None = None,
    indexable: bool | None = None,
) -> tuple[str, list[object]]:
    """Construit les filtres communs Explore sur `log_hits`."""
    metric_filter: str | None = None
    if segment is not None:
        status_min = segment.status_min
        status_max = segment.status_max
        template = segment.template
        template_glob = segment.template_glob
        template_regex = segment.template_regex
        indexable = segment.indexable
        metric_filter = segment.metric_filter
        # Phase 6.1 étape 2 — bot_family d'un segment nommé : le param
        # Query explicite de l'endpoint garde la priorité.
        if bot_family is None:
            bot_family = segment.bot_family
    pieces: list[str] = []
    params: list[object] = []
    url_clause, url_params = build_url_clause(filters)
    if url_clause:
        pieces.append(url_clause)
        params.extend(url_params)
    # T-B-54 — filtre vhost. _segment_clause cible toujours ``log_hits``,
    # qui porte la colonne ``host`` depuis la migration 0010.
    host_clause, host_params = build_host_clause(filters.host)
    if host_clause:
        pieces.append(host_clause)
        params.extend(host_params)
    if bot_family is not None:
        pieces.append("bot_family = ?")
        params.append(bot_family)
    if status_min is not None:
        pieces.append("status >= ?")
        params.append(status_min)
    if status_max is not None:
        pieces.append("status <= ?")
        params.append(status_max)
    if template is not None:
        pieces.append("COALESCE(page_template, '__unknown__') = ?")
        params.append(template)
    if template_glob is not None:
        pieces.append("COALESCE(page_template, '') LIKE ?")
        params.append(template_glob)
    if template_regex is not None:
        validate_regex_filter(template_regex)
        pieces.append("regexp_matches(COALESCE(page_template, ''), ?)")
        params.append(template_regex)
    if indexable is not None:
        pieces.append("page_indexable = ?")
        params.append(indexable)
    if metric_filter is not None:
        # Phase 6.2 étape 2 — semi-jointure sur url_metrics : « pages à
        # marge > 50 jamais crawlées » et consorts.
        metric_clause, metric_params = parse_metric_filter(metric_filter)
        pieces.append(metric_clause)
        params.extend(metric_params)
    return " AND ".join(pieces), params


@router.get(
    "/{session_id}/stats",
    response_model=None,
    summary=(
        "Synthese globale. Si ?from/?to et ?compare_to sont fournis, "
        "retourne {current, previous, delta_pct} (T-B-30)."
    ),
)
async def stats(
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = Query(default=None),
    compare_to: str | None = Query(default=None),
    session_id: str = Depends(validated_session_id),
) -> Any:
    _ensure_processed(session_id)
    period = parse_period_params(from_, to, compare_to)
    current = aggregator.stats_summary(
        session_id,
        date_from=period.current_from,
        date_to=period.current_to,
    )
    if not period.has_previous:
        return StatsSummary(**current) if current else StatsSummary()
    previous = aggregator.stats_summary(
        session_id,
        date_from=period.previous_from,
        date_to=period.previous_to,
    )
    delta = compute_deltas(
        current,
        previous,
        fields=["total_hits", "unique_urls", "unique_ips", "window_days"],
    )
    return {
        "current": current or {},
        "previous": previous or {},
        "delta_pct": delta,
    }


@router.get(
    "/{session_id}/coverage",
    response_model=CoverageReport,
    summary=(
        "Phase 6.3 — complétude temporelle des logs : jours manquants et "
        "jours à couverture horaire partielle entre le premier et le "
        "dernier hit."
    ),
)
async def coverage(
    session_id: str = Depends(validated_session_id),
) -> CoverageReport:
    _ensure_processed(session_id)
    report = aggregator.coverage_gaps(session_id)
    if not report:
        raise HTTPException(status_code=409, detail="session has no hits yet")
    return CoverageReport(**report)


@router.get(
    "/{session_id}/bots",
    response_model=list[BotFamilyStat],
    summary="Répartition par bot family",
)
async def bots(
    bot_family: OptionalBotFamilyParam = None,
    segment: SegmentFilters = Depends(segment_filters_query),
    filters: UrlFilters = Depends(url_filters_query),
    session_id: str = Depends(validated_session_id),
) -> list[BotFamilyStat]:
    _ensure_processed(session_id)
    clause, params = _segment_clause(
        filters,
        bot_family=bot_family,
        segment=segment,
    )
    return [
        BotFamilyStat(**row)
        for row in aggregator.hits_by_bot_family(
            session_id,
            filters_clause=clause,
            filters_params=params,
        )
    ]


@router.get(
    "/{session_id}/dashboard-summary",
    response_model=DashboardSummary,
    summary="Payload groupe pour le dashboard de detail session",
)
async def dashboard_summary(
    session_id: str = Depends(validated_session_id),
) -> DashboardSummary:
    _ensure_processed(session_id)
    cached = analytics_cache.get_dashboard_summary(session_id)
    if cached is not None:
        return DashboardSummary(**cached)
    return DashboardSummary(**analytics_cache.refresh_dashboard_summary(session_id))


@router.get(
    "/{session_id}/segment-summary",
    response_model=SegmentSummary,
    summary="Preview KPI d'un segment Explore filtre.",
)
async def segment_summary_endpoint(
    bot_family: OptionalBotFamilyParam = None,
    segment: SegmentFilters = Depends(segment_filters_query),
    filters: UrlFilters = Depends(url_filters_query),
    session_id: str = Depends(validated_session_id),
) -> SegmentSummary:
    _ensure_processed(session_id)
    clause, params = _segment_clause(
        filters,
        bot_family=bot_family,
        segment=segment,
    )
    raw = aggregator.segment_summary(
        session_id,
        where_clause=clause,
        where_params=params,
    )
    return SegmentSummary(**raw) if raw else SegmentSummary()


@router.get(
    "/{session_id}/timeline",
    response_model=list[TimelinePoint],
    summary="Hits par jour",
)
async def timeline(
    bot_family: OptionalBotFamilyParam = None,
    segment: SegmentFilters = Depends(segment_filters_query),
    filters: UrlFilters = Depends(url_filters_query),
    session_id: str = Depends(validated_session_id),
) -> list[TimelinePoint]:
    _ensure_processed(session_id)
    clause, params = _segment_clause(
        filters,
        bot_family=None,
        segment=segment,
    )
    return [
        TimelinePoint(**row)
        for row in aggregator.hits_timeline(
            session_id,
            bot_family=bot_family,
            filters_clause=clause,
            filters_params=params,
        )
    ]


@router.get(
    "/{session_id}/status-codes",
    response_model=StatusCodeDistribution,
    summary="Distribution status codes",
)
async def status_codes(
    bot_family: BotFamilyParam = "googlebot",
    segment: SegmentFilters = Depends(segment_filters_query),
    filters: UrlFilters = Depends(url_filters_query),
    session_id: str = Depends(validated_session_id),
) -> StatusCodeDistribution:
    _ensure_processed(session_id)
    clause, params = _segment_clause(
        filters,
        bot_family=None,
        segment=segment,
    )
    return StatusCodeDistribution(
        root=aggregator.status_code_distribution(
            session_id,
            bot_family=bot_family,
            filters_clause=clause,
            filters_params=params,
        )
    )


@router.get(
    "/{session_id}/status-codes/timeline",
    response_model=list[StatusTimelinePoint],
    summary="T-B-32 — pivot status codes (2xx/3xx/4xx/5xx) par jour ou par heure",
)
async def status_codes_timeline_endpoint(
    bot_family: BotFamilyParam = "googlebot",
    bucket: str = Query(default="day", pattern=r"^(day|hour)$"),
    filters: UrlFilters = Depends(url_filters_query),
    session_id: str = Depends(validated_session_id),
) -> list[StatusTimelinePoint]:
    _ensure_processed(session_id)
    clause, fparams = build_log_hits_clause(filters)
    rows = aggregator.status_codes_timeline(
        session_id,
        bot_family=bot_family,
        bucket=bucket,
        url_filters_clause=clause,
        url_filters_params=fparams,
    )
    return [StatusTimelinePoint(**r) for r in rows]


@router.get(
    "/{session_id}/waste",
    response_model=WasteBreakdown,
    summary="Décomposition gaspillage",
)
async def waste(
    bot_family: BotFamilyParam = "googlebot",
    segment: SegmentFilters = Depends(segment_filters_query),
    filters: UrlFilters = Depends(url_filters_query),
    session_id: str = Depends(validated_session_id),
) -> WasteBreakdown:
    _ensure_processed(session_id)
    clause, params = _segment_clause(
        filters,
        bot_family=None,
        segment=segment,
    )
    raw = aggregator.crawl_waste_breakdown(
        session_id,
        bot_family=bot_family,
        filters_clause=clause,
        filters_params=params,
    )
    if not raw:
        return _WasteSchema()
    # raw["total"] peut être 0 ; on remplit ce qui est présent
    return _WasteSchema(**{k: v for k, v in raw.items() if v is not None})


_TOP_URLS_SORT_WHITELIST = {"hits", "days_crawled", "url_path"}


@router.get(
    "/{session_id}/top-urls",
    response_model=Page[TopUrlRow],
    summary=(
        "Top URLs crawlées (paginées, tri par défaut hits:desc). "
        "Export csv|xlsx|parquet via ?format= ou header Accept."
    ),
)
async def top_urls(
    request: Request,
    bot_family: BotFamilyParam = "googlebot",
    segment: SegmentFilters = Depends(segment_filters_query),
    page_params: PaginationParams = Depends(pagination),
    sort: SortQueryParam = None,
    filters: UrlFilters = Depends(url_filters_query),
    format: str | None = Query(default=None, description="csv|xlsx|parquet"),
    session_id: str = Depends(validated_session_id),
) -> Any:
    _ensure_processed(session_id)
    sort_field, sort_dir = parse_sort(
        sort,
        whitelist=_TOP_URLS_SORT_WHITELIST,
        default_field="hits",
        default_dir="desc",
    )
    clause, fparams = _segment_clause(
        filters,
        bot_family=None,
        segment=segment,
    )
    fmt = export_format_from_request(request, format)
    if fmt is not None:
        # Export bypass pagination → on prend tout (jusqu'au max raisonnable)
        rows = aggregator.top_crawled_urls(
            session_id,
            bot_family=bot_family,
            limit=100_000,
            offset=0,
            sort_field=sort_field,
            sort_dir=sort_dir,
            url_filters_clause=clause,
            url_filters_params=fparams,
        )
        return export_response(
            rows,
            columns=["url_path", "hits", "days_crawled", "last_seen", "template", "indexable"],
            filename="top-urls",
            fmt=fmt,
        )
    rows, total = aggregator.top_crawled_urls_page(
        session_id,
        bot_family=bot_family,
        limit=page_params.limit,
        offset=page_params.offset,
        sort_field=sort_field,
        sort_dir=sort_dir,
        url_filters_clause=clause,
        url_filters_params=fparams,
    )
    items = [TopUrlRow(**row) for row in rows]
    return Page[TopUrlRow].build(
        items=items,
        total=total,
        page=page_params.page,
        per_page=page_params.per_page,
    )


@router.get(
    "/{session_id}/frequency",
    response_model=CrawlFrequencyDistribution,
    summary="Distribution fréquence",
)
async def frequency(
    bot_family: BotFamilyParam = "googlebot",
    segment: SegmentFilters = Depends(segment_filters_query),
    filters: UrlFilters = Depends(url_filters_query),
    session_id: str = Depends(validated_session_id),
) -> CrawlFrequencyDistribution:
    _ensure_processed(session_id)
    clause, params = _segment_clause(
        filters,
        bot_family=None,
        segment=segment,
    )
    raw = aggregator.crawl_frequency_distribution(
        session_id,
        bot_family=bot_family,
        filters_clause=clause,
        filters_params=params,
    )
    return CrawlFrequencyDistribution(**raw) if raw else CrawlFrequencyDistribution()


@router.get(
    "/{session_id}/ttfb",
    response_model=list[TtfbByBotRow],
    summary="Avg + p95 TTFB par bot",
)
async def ttfb(
    session_id: str = Depends(validated_session_id),
) -> list[TtfbByBotRow]:
    _ensure_processed(session_id)
    return [TtfbByBotRow(**row) for row in aggregator.avg_ttfb_by_bot(session_id)]


@router.get(
    "/{session_id}/orphans",
    response_model=list[OrphanRow],
    summary="URLs orphelines crawlées",
)
async def orphans(
    request: Request,
    bot_family: BotFamilyParam = "googlebot",
    min_hits: MinHitsParam = 1,
    filters: UrlFilters = Depends(url_filters_query),
    format: str | None = Query(default=None, description="csv|xlsx|parquet"),
    session_id: str = Depends(validated_session_id),
) -> Any:
    _ensure_processed(session_id)
    clause, fparams = build_log_hits_clause(filters)
    rows = aggregator.orphan_pages(
        session_id,
        bot_family=bot_family,
        min_hits=min_hits,
        url_filters_clause=clause,
        url_filters_params=fparams,
    )
    fmt = export_format_from_request(request, format)
    if fmt is not None:
        return export_response(
            rows,
            columns=["url_path", "hits", "first_seen", "last_seen"],
            filename="orphans",
            fmt=fmt,
        )
    return [OrphanRow(**row) for row in rows]


@router.get(
    "/{session_id}/stale",
    response_model=list[StaleRow],
    summary="URLs sans hit ≥30j",
)
async def stale(
    request: Request,
    bot_family: BotFamilyParam = "googlebot",
    min_days: MinDaysParam = 30,
    filters: UrlFilters = Depends(url_filters_query),
    format: str | None = Query(default=None, description="csv|xlsx|parquet"),
    session_id: str = Depends(validated_session_id),
) -> Any:
    _ensure_processed(session_id)
    clause, fparams = build_log_hits_clause(filters)
    rows = aggregator.stale_pages(
        session_id,
        bot_family=bot_family,
        min_days_silent=min_days,
        url_filters_clause=clause,
        url_filters_params=fparams,
    )
    fmt = export_format_from_request(request, format)
    if fmt is not None:
        return export_response(
            rows,
            columns=["url_path", "template", "total_hits", "last_seen", "days_since"],
            filename="stale",
            fmt=fmt,
        )
    return [StaleRow(**row) for row in rows]


@router.get(
    "/{session_id}/by-template",
    response_model=list[HitsByTemplateRow],
    summary="Budget crawl par template. Export csv|xlsx|json|parquet via ?format=.",
)
async def by_template(
    request: Request,
    bot_family: BotFamilyParam = "googlebot",
    segment: SegmentFilters = Depends(segment_filters_query),
    filters: UrlFilters = Depends(url_filters_query),
    format: str | None = Query(default=None, description="csv|xlsx|json|parquet"),
    session_id: str = Depends(validated_session_id),
) -> Any:
    _ensure_processed(session_id)
    clause, fparams = _segment_clause(
        filters,
        bot_family=None,
        segment=segment,
    )
    rows = aggregator.hits_by_template(
        session_id,
        bot_family=bot_family,
        url_filters_clause=clause,
        url_filters_params=fparams,
    )
    fmt = export_format_from_request(request, format)
    if fmt is not None:
        return export_response(
            rows,
            columns=["template", "urls", "hits", "avg_ttfb_ms"],
            filename="by-template",
            fmt=fmt,
        )
    return [HitsByTemplateRow(**row) for row in rows]


@router.post(
    "/{session_id}/exports",
    response_model=ExportJobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Cree un job d'export async pour les gros volumes.",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def create_export_job(
    resource: ExportResource = Query(
        ...,
        description="Dataset a exporter.",
    ),
    export_format: ExportFormat = Query(
        default="csv",
        alias="format",
        description="csv|xlsx|json|parquet",
    ),
    bot_family: BotFamilyParam = "googlebot",
    segment: SegmentFilters = Depends(segment_filters_query),
    filters: UrlFilters = Depends(url_filters_query),
    sort: SortQueryParam = None,
    min_hits: MinHitsParam = 1,
    min_days: MinDaysParam = 30,
    limit: int | None = Query(default=None, ge=1, le=1_000_000),
    status_min: int | None = Query(default=None, ge=100, le=599),
    status_max: int | None = Query(default=None, ge=100, le=599),
    url_glob: str | None = Query(default=None, max_length=200),
    session_id: str = Depends(validated_session_id),
) -> ExportJobAccepted:
    _ensure_processed(session_id)
    sort_field, sort_dir = parse_sort(
        sort,
        whitelist=_TOP_URLS_SORT_WHITELIST,
        default_field="hits",
        default_dir="desc",
    )
    if resource in {"top-urls", "by-template"}:
        clause, params = _segment_clause(
            filters,
            bot_family=None,
            segment=segment,
        )
    else:
        # ``orphans`` / ``stale`` / ``sample-hits`` exports vont chercher
        # dans log_hits → host filter pertinent. Les autres ressources
        # (sitemap-only) ne passent pas par ces branches.
        clause, params = build_log_hits_clause(filters)
    spec = ExportJobSpec(
        resource=resource,
        fmt=export_format,
        bot_family=bot_family,
        filters_clause=clause,
        filters_params=params,
        sort_field=sort_field,
        sort_dir=sort_dir,
        min_hits=min_hits,
        min_days=min_days,
        limit=limit,
        status_min=status_min,
        status_max=status_max,
        url_glob=url_glob,
    )
    job = enqueue_export_job(session_id, spec)
    _dispatch_export_or_fail(job.id)
    file_name = job.file_name or f"{resource}.{export_format}"
    return ExportJobAccepted(
        job_id=job.id,
        session_id=session_id,
        resource=resource,
        format=export_format,
        file_name=file_name,
        poll_url=f"/api/v1/jobs/{job.id}",
        stream_url=f"/api/v1/jobs/{job.id}/stream",
        download_url=f"/api/v1/sessions/{session_id}/exports/{job.id}/download",
    )


@router.post(
    "/{session_id}/exports/{job_id}/retry",
    response_model=ExportJobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Relance un job d'export echoue a partir de sa specification sauvegardee.",
    dependencies=[Depends(require_role("editor", "admin"))],
)
def retry_export_job(
    session_id: str = Depends(validated_session_id),
    job_id: str = Depends(validated_export_job_id),
) -> ExportJobAccepted:
    _ensure_processed(session_id)
    failed = _get_session_export_job(session_id, job_id)
    if failed.state != "failed":
        raise HTTPException(status_code=409, detail=f"export job is {failed.state}")
    spec_path = _export_artifact_path(failed)
    if spec_path is None or not spec_path.exists() or not spec_path.is_file():
        raise HTTPException(status_code=409, detail="export request spec unavailable")

    spec = read_export_spec(spec_path)
    job = enqueue_export_job(session_id, spec)
    _dispatch_export_or_fail(job.id)
    file_name = job.file_name or f"{spec.resource}.{spec.fmt}"
    audit.record(
        action="export.retry",
        target_type="job",
        target_id=job.id,
        payload={"source_job_id": failed.id, "session_id": session_id},
    )
    return ExportJobAccepted(
        job_id=job.id,
        session_id=session_id,
        resource=spec.resource,
        format=spec.fmt,
        file_name=file_name,
        poll_url=f"/api/v1/jobs/{job.id}",
        stream_url=f"/api/v1/jobs/{job.id}/stream",
        download_url=f"/api/v1/sessions/{session_id}/exports/{job.id}/download",
    )


@router.delete(
    "/{session_id}/exports/{job_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Supprime un job d'export termine ou echoue et son artefact.",
    dependencies=[Depends(require_role("editor", "admin"))],
)
def delete_export_job(
    session_id: str = Depends(validated_session_id),
    job_id: str = Depends(validated_export_job_id),
) -> Response:
    job = _get_session_export_job(session_id, job_id)
    if job.state in {"queued", "running"}:
        raise HTTPException(status_code=409, detail=f"export job is {job.state}")
    path = _export_artifact_path(job)
    if path is not None and path.exists() and path.is_file():
        path.unlink()
    jobs.delete_job(job.id)
    audit.record(
        action="export.delete",
        target_type="job",
        target_id=job.id,
        payload={"session_id": session_id, "state": job.state},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{session_id}/exports/{job_id}/download",
    summary="Telecharge le fichier produit par un job d'export async.",
)
def download_export_job(
    session_id: str = Depends(validated_session_id),
    job_id: str = Depends(validated_export_job_id),
) -> FileResponse:
    job = _get_session_export_job(session_id, job_id)
    if job.state != "done":
        raise HTTPException(status_code=409, detail=f"export job is {job.state}")
    path = _export_artifact_path(job)
    if path is None or not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail=f"export file not found: {job_id}")
    suffix = path.suffix.lower().lstrip(".")
    media_type = next(
        (value for key, value in EXPORT_MEDIA_TYPES.items() if key == suffix),
        "application/octet-stream",
    )
    return FileResponse(
        path,
        media_type=media_type,
        filename=job.file_name or path.name,
    )


@router.get(
    "/{session_id}/mobile-first",
    response_model=MobileFirstRatio,
    summary="Ratio mobile vs desktop Googlebot",
)
async def mobile_first(
    session_id: str = Depends(validated_session_id),
) -> MobileFirstRatio:
    _ensure_processed(session_id)
    raw = aggregator.mobile_first_ratio(session_id)
    return MobileFirstRatio(**raw) if raw else MobileFirstRatio()


# ============================================================================
# Sitemap (T-B-28)
# ============================================================================


@router.post(
    "/{session_id}/sitemap",
    response_model=SitemapIngestResult,
    summary="Ingere un sitemap (URL ou upload XML) pour la session",
    description=(
        "Body JSON ``{url: ...}`` pour fetcher un sitemap.xml/robots.txt "
        "depuis le réseau, OU upload multipart `file=` pour un sitemap "
        "déjà téléchargé. Le tableau d'URLs précédent (s'il existe) est "
        "remplacé intégralement."
    ),
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def ingest_sitemap(
    payload: SitemapIngestRequest | None = None,
    file: UploadFile | None = File(default=None),
    session_id: str = Depends(validated_session_id),
) -> SitemapIngestResult:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")

    if (payload is None or not payload.url) and file is None:
        raise HTTPException(
            status_code=422,
            detail="provide either body.url or multipart file=",
        )

    fetched_sitemaps: list[str] = []
    errors: list[dict[str, str]] = []

    if file is not None:
        data = await file.read()
        try:
            res = parse_sitemap_bytes(data, source_url=file.filename or "<upload>")
        except SitemapError as exc:
            raise HTTPException(
                status_code=422,
                detail=f"sitemap upload invalid ({exc.reason})",
            ) from exc
        urls = res.urls
        fetched_sitemaps.append(file.filename or "<upload>")
    else:
        assert payload is not None
        result = await fetch_sitemap(payload.url)
        urls = result.urls
        fetched_sitemaps = list(result.fetched_sitemaps)
        errors = [{"url": e.url, "reason": e.reason} for e in result.errors]
        if not urls and errors:
            raise HTTPException(
                status_code=422,
                detail=f"no urls extracted, errors={errors}",
            )

    n = replace_sitemap_urls(
        session_id,
        urls,
        source_sitemap=fetched_sitemaps[0] if fetched_sitemaps else "<unknown>",
    )
    audit.record(
        action="session.sitemap_ingest",
        target_type="session",
        target_id=session_id,
        payload={
            "urls_indexed": n,
            "fetched_sitemaps": fetched_sitemaps,
            "errors_count": len(errors),
        },
    )
    return SitemapIngestResult(
        urls_indexed=n,
        fetched_sitemaps=fetched_sitemaps,
        errors=errors,
    )


@router.get(
    "/{session_id}/discovery",
    response_model=DiscoveryReport,
    summary="T-B-31 — time-to-discover : delta first_hit - sitemap.lastmod",
)
async def discovery(
    bot_family: BotFamilyParam = "googlebot",
    session_id: str = Depends(validated_session_id),
) -> DiscoveryReport:
    _ensure_processed(session_id)
    raw = aggregator.time_to_discover(session_id, bot_family=bot_family)
    if not raw:
        return DiscoveryReport()
    return DiscoveryReport(**raw)


@router.get(
    "/{session_id}/sitemap-lag",
    response_model=list[SitemapLagRow],
    summary="T-B-36 — URLs sitemap avec lastmod recent mais 0 hit du bot",
)
async def sitemap_lag_endpoint(
    bot_family: BotFamilyParam = "googlebot",
    limit: int = Query(default=200, ge=1, le=1000),
    session_id: str = Depends(validated_session_id),
) -> list[SitemapLagRow]:
    _ensure_processed(session_id)
    rows = aggregator.sitemap_lag(session_id, bot_family=bot_family, limit=limit)
    return [SitemapLagRow(**r) for r in rows]


@router.get(
    "/{session_id}/sitemap-coverage",
    response_model=SitemapCoverage,
    summary="Croise sitemap × logs et retourne 4 buckets",
)
async def sitemap_coverage_endpoint(
    bot_family: BotFamilyParam = "googlebot",
    session_id: str = Depends(validated_session_id),
) -> SitemapCoverage:
    _ensure_processed(session_id)
    raw = aggregator.sitemap_coverage(session_id, bot_family=bot_family)
    return SitemapCoverage(**raw) if raw else SitemapCoverage()


@router.get(
    "/{session_id}/sample-hits",
    response_model=list[SampleHitRow],
    summary="Échantillon de hits bruts (debug parsing + UI inspection)",
)
async def sample_hits(
    request: Request,
    bot_family: OptionalBotFamilyParam = None,
    status_min: int | None = Query(default=None, ge=100, le=599),
    status_max: int | None = Query(default=None, ge=100, le=599),
    url_glob: str | None = Query(
        default=None,
        max_length=200,
        description="(legacy) Pattern SQL LIKE — `%` et `_` autorisés.",
    ),
    limit: int = Query(default=100, ge=1, le=1000),
    filters: UrlFilters = Depends(url_filters_query),
    format: str | None = Query(default=None, description="csv|xlsx|parquet"),
    session_id: str = Depends(validated_session_id),
) -> Any:
    _ensure_processed(session_id)
    clause, fparams = build_log_hits_clause(filters)
    rows = aggregator.sample_hits(
        session_id,
        bot_family=bot_family,
        status_min=status_min,
        status_max=status_max,
        url_glob=url_glob,
        url_filters_clause=clause,
        url_filters_params=fparams,
        limit=limit,
    )
    fmt = export_format_from_request(request, format)
    if fmt is not None:
        cols = [
            "ts",
            "method",
            "url_path",
            "url_query",
            "status",
            "response_time_ms",
            "bytes_sent",
            "client_ip",
            "user_agent",
            "bot_family",
            "bot_subtype",
            "bot_verified",
            "bot_spoofed",
            "bot_verification",
            "bot_verification_reason",
            "bot_verification_source",
        ]
        return export_response(rows, columns=cols, filename="sample-hits", fmt=fmt)
    return [SampleHitRow(**row) for row in rows]


# ============================================================================
# EXT-1 — desindexation risk (130 jours rule)
# ============================================================================


@router.get(
    "/{session_id}/desindexation-risk",
    response_model=Page[DesindexRiskRow],
    summary="EXT-1 — URLs à risque de désindexation (silence > N jours, default 130).",
)
async def desindexation_risk(
    days: int = Query(default=130, ge=1, le=3650),
    bot_family: BotFamilyParam = "googlebot",
    page_params: PaginationParams = Depends(pagination),
    session_id: str = Depends(validated_session_id),
) -> Page[DesindexRiskRow]:
    _ensure_processed(session_id)
    rows, total = aggregator.pages_at_desindex_risk_page(
        session_id,
        days_threshold=days,
        bot_family=bot_family,
        limit=page_params.limit,
        offset=page_params.offset,
    )
    return Page[DesindexRiskRow].build(
        items=[DesindexRiskRow(**r) for r in rows],
        total=total,
        page=page_params.page,
        per_page=page_params.per_page,
    )


# ============================================================================
# EXT-2 — cache 304 isolation
# ============================================================================


@router.get(
    "/{session_id}/cache-hits",
    response_model=CacheHitsResponse,
    summary="EXT-2 — décompte des status=304 par bot family + timeline.",
)
async def cache_hits(
    bot_family: OptionalBotFamilyParam = None,
    session_id: str = Depends(validated_session_id),
) -> CacheHitsResponse:
    _ensure_processed(session_id)
    raw = aggregator.cache_hits_summary(session_id, bot_family=bot_family)
    return CacheHitsResponse(
        by_family=[CacheByFamilyRow(**r) for r in raw["by_family"]],
        timeline=[CacheTimelinePoint(**t) for t in raw["timeline"]],
    )


# ============================================================================
# EXT-3 — active vs inactive pages
# ============================================================================


@router.get(
    "/{session_id}/active-pages",
    response_model=None,
    summary=(
        "EXT-3 — pages actives (referer SEO Google/Bing/DuckDuckGo) ou "
        "inactives (bot-hit mais 0 SEO referer)."
    ),
)
async def active_pages(
    status_filter: str = Query(default="active", alias="status", pattern=r"^(active|inactive)$"),
    bot_family: OptionalBotFamilyParam = None,
    segment: SegmentFilters = Depends(segment_filters_query),
    count_only: bool = False,
    filters: UrlFilters = Depends(url_filters_query),
    page_params: PaginationParams = Depends(pagination),
    session_id: str = Depends(validated_session_id),
) -> Any:
    _ensure_processed(session_id)
    clause, params = _segment_clause(
        filters,
        bot_family=None,
        segment=segment,
    )
    rows = aggregator.active_pages_segmented_summary(
        session_id,
        status=status_filter,
        bot_family=bot_family,
        limit=100_000 if count_only else page_params.limit,
        offset=page_params.offset,
        filters_clause=clause,
        filters_params=params,
    )
    if count_only:
        return {"count": len(rows)}
    return [ActivePageRow(**r) for r in rows]


# ============================================================================
# EXT-6 — depth x frequency (3-clicks rule)
# ============================================================================


@router.get(
    "/{session_id}/depth-frequency",
    response_model=DepthFrequencyResponse,
    summary="EXT-6 — crawl frequency par bucket de profondeur (3-clicks rule).",
)
async def depth_frequency(
    bot_family: BotFamilyParam = "googlebot",
    segment: SegmentFilters = Depends(segment_filters_query),
    filters: UrlFilters = Depends(url_filters_query),
    session_id: str = Depends(validated_session_id),
) -> DepthFrequencyResponse:
    _ensure_processed(session_id)
    clause, params = _segment_clause(
        filters,
        bot_family=None,
        segment=segment,
    )
    raw = aggregator.crawl_by_depth(
        session_id,
        bot_family=bot_family,
        filters_clause=clause,
        filters_params=params,
    )
    return DepthFrequencyResponse(
        rows=[DepthFrequencyRow(**r) for r in raw["rows"]],
        three_clicks_warning=raw["three_clicks_warning"],
    )


# ============================================================================
# T-B-46 — diff entre deux périodes
# ============================================================================


@router.get(
    "/{session_id}/diff",
    response_model=DiffResponse,
    summary="T-B-46 — top URLs delta entre 2 fenetres temporelles.",
)
async def diff_endpoint(
    dimension: str = Query(default="hits", pattern=r"^(hits|status_5xx|avg_ttfb)$"),
    from_a: str = Query(..., description="ISO YYYY-MM-DD début période A."),
    to_a: str = Query(..., description="ISO YYYY-MM-DD fin période A."),
    from_b: str = Query(..., description="ISO YYYY-MM-DD début période B."),
    to_b: str = Query(..., description="ISO YYYY-MM-DD fin période B."),
    template: str | None = Query(default=None, max_length=120),
    bot_family: BotFamilyParam = "googlebot",
    limit: int = Query(default=50, ge=1, le=500),
    session_id: str = Depends(validated_session_id),
) -> DiffResponse:
    _ensure_processed(session_id)
    # Valider l'ordre des dates
    if from_a > to_a:
        raise HTTPException(status_code=422, detail="from_a > to_a")
    if from_b > to_b:
        raise HTTPException(status_code=422, detail="from_b > to_b")
    rows = aggregator.diff_top_urls(
        session_id,
        template=template,
        dimension=dimension,
        from_a=from_a,
        to_a=to_a,
        from_b=from_b,
        to_b=to_b,
        bot_family=bot_family,
        limit=limit,
    )
    return DiffResponse(
        rows=[DiffRow(**r) for r in rows],
        dimension=dimension,
        template=template,
        period_a={"from": from_a, "to": to_a},
        period_b={"from": from_b, "to": to_b},
    )


# ============================================================================
# T-B-47 — heatmap horaire DOW x hour
# ============================================================================


@router.get(
    "/{session_id}/heatmap-hours",
    response_model=list[HeatmapCell],
    summary="T-B-47 — heatmap DOW (0=lundi) x heure (0-23) des hits.",
)
async def heatmap_hours(
    bot_family: OptionalBotFamilyParam = None,
    session_id: str = Depends(validated_session_id),
) -> list[HeatmapCell]:
    _ensure_processed(session_id)
    rows = aggregator.hits_heatmap(session_id, bot_family=bot_family)
    return [HeatmapCell(**r) for r in rows]


# ============================================================================
# T-B-48 — url param patterns
# ============================================================================


@router.get(
    "/{session_id}/url-param-patterns",
    response_model=list[UrlParamPatternRow],
    summary="T-B-48 — fingerprints des url_query (clés triées) + flag session-id.",
)
async def url_param_patterns(
    limit: int = Query(default=100, ge=1, le=500),
    min_occurrences: int = Query(default=5, ge=1, le=10_000),
    session_id: str = Depends(validated_session_id),
) -> list[UrlParamPatternRow]:
    _ensure_processed(session_id)
    rows = aggregator.url_param_patterns(session_id, limit=limit, min_occurrences=min_occurrences)
    return [UrlParamPatternRow(**r) for r in rows]


# ============================================================================
# Phase 5 — Visualizations Botify-grade (F5B-1 ... F5B-8)
# ============================================================================


@router.get(
    "/{session_id}/crawl-by-bot-timeline",
    response_model=CrawlByBotTimeline,
    summary="F5B-1 — timeline par famille de bot (1 serie par bot, top 10 par defaut).",
)
async def crawl_by_bot_timeline(
    families: str | None = Query(
        default=None,
        max_length=512,
        description="Liste comma-separee de bot families (max 20). None = top 10 par hits.",
    ),
    granularity: str = Query(default="day", pattern=r"^(day|hour)$"),
    session_id: str = Depends(validated_session_id),
) -> CrawlByBotTimeline:
    _ensure_processed(session_id)
    fam_list: list[str] | None = None
    if families:
        parsed = [p.strip() for p in families.split(",") if p.strip()]
        if len(parsed) > 20:
            raise HTTPException(
                status_code=422,
                detail="too many families (max 20)",
            )
        fam_list = parsed
    raw = aggregator_viz.crawl_by_bot_timeline(
        session_id,
        bot_families=fam_list,
        granularity="hour" if granularity == "hour" else "day",
    )
    return CrawlByBotTimeline(**raw)


@router.get(
    "/{session_id}/discovery-funnel",
    response_model=DiscoveryFunnel,
    summary="F5B-2 — funnel SEO 5 etapes (sitemap -> crawled -> indexable -> 2xx -> active).",
)
async def discovery_funnel(
    bot_family: BotFamilyParam = "googlebot",
    segment: SegmentFilters = Depends(segment_filters_query),
    filters: UrlFilters = Depends(url_filters_query),
    session_id: str = Depends(validated_session_id),
) -> DiscoveryFunnel:
    _ensure_processed(session_id)
    clause, params = _segment_clause(
        filters,
        bot_family=None,
        segment=segment,
    )
    sitemap_clause, sitemap_params = build_url_clause(filters)
    raw = aggregator_viz.discovery_funnel(
        session_id,
        bot_family=bot_family,
        filters_clause=clause,
        filters_params=params,
        sitemap_filters_clause=sitemap_clause,
        sitemap_filters_params=sitemap_params,
    )
    return DiscoveryFunnel(**raw)


@router.get(
    "/{session_id}/crawl-ratio-by-template",
    response_model=CrawlRatioByTemplateResponse,
    summary="F5B-3 — ratio URLs crawlees / URLs connues par template (worst first).",
)
async def crawl_ratio_by_template(
    bot_family: BotFamilyParam = "googlebot",
    segment: SegmentFilters = Depends(segment_filters_query),
    filters: UrlFilters = Depends(url_filters_query),
    session_id: str = Depends(validated_session_id),
) -> CrawlRatioByTemplateResponse:
    _ensure_processed(session_id)
    clause, params = _segment_clause(
        filters,
        bot_family=None,
        segment=segment,
    )
    raw = aggregator_viz.crawl_ratio_by_template(
        session_id,
        bot_family=bot_family,
        filters_clause=clause,
        filters_params=params,
    )
    return CrawlRatioByTemplateResponse(**raw)


@router.get(
    "/{session_id}/days-since-crawl-histogram",
    response_model=DaysSinceCrawlHistogram,
    summary="F5B-4 — distribution des jours depuis le dernier hit Googlebot (bucketise).",
)
async def days_since_crawl_histogram(
    bot_family: BotFamilyParam = "googlebot",
    segment: SegmentFilters = Depends(segment_filters_query),
    filters: UrlFilters = Depends(url_filters_query),
    session_id: str = Depends(validated_session_id),
) -> DaysSinceCrawlHistogram:
    _ensure_processed(session_id)
    clause, params = _segment_clause(
        filters,
        bot_family=None,
        segment=segment,
    )
    raw = aggregator_viz.days_since_crawl_histogram(
        session_id,
        bot_family=bot_family,
        filters_clause=clause,
        filters_params=params,
    )
    return DaysSinceCrawlHistogram(**raw)


@router.get(
    "/{session_id}/mobile-desktop-by-template",
    response_model=MobileDesktopByTemplate,
    summary="F5B-5 — split Googlebot Smartphone vs Desktop par template.",
)
async def mobile_desktop_by_template(
    bot_family: BotFamilyParam = "googlebot",
    segment: SegmentFilters = Depends(segment_filters_query),
    filters: UrlFilters = Depends(url_filters_query),
    session_id: str = Depends(validated_session_id),
) -> MobileDesktopByTemplate:
    _ensure_processed(session_id)
    clause, params = _segment_clause(
        filters,
        bot_family=None,
        segment=segment,
    )
    raw = aggregator_viz.mobile_desktop_by_template(
        session_id,
        bot_family=bot_family,
        filters_clause=clause,
        filters_params=params,
    )
    return MobileDesktopByTemplate(**raw)


@router.get(
    "/{session_id}/bot-by-template-heatmap",
    response_model=BotByTemplateHeatmap,
    summary="F5B-6 — matrice (bot family) x (template) des hits.",
)
async def bot_by_template_heatmap(
    max_bots: int = Query(default=12, ge=1, le=50),
    max_templates: int = Query(default=20, ge=1, le=100),
    session_id: str = Depends(validated_session_id),
) -> BotByTemplateHeatmap:
    _ensure_processed(session_id)
    raw = aggregator_viz.bot_by_template_heatmap(
        session_id,
        max_bots=max_bots,
        max_templates=max_templates,
    )
    return BotByTemplateHeatmap(**raw)


@router.get(
    "/{session_id}/status-code-matrix",
    response_model=StatusCodeMatrix,
    summary="F5B-7 — matrice (jour) x (classe + codes specifiques).",
)
async def status_code_matrix(
    bot_family: OptionalBotFamilyParam = None,
    segment: SegmentFilters = Depends(segment_filters_query),
    filters: UrlFilters = Depends(url_filters_query),
    session_id: str = Depends(validated_session_id),
) -> StatusCodeMatrix:
    _ensure_processed(session_id)
    clause, params = _segment_clause(
        filters,
        bot_family=None,
        segment=segment,
    )
    raw = aggregator_viz.status_code_matrix(
        session_id,
        bot_family=bot_family,
        filters_clause=clause,
        filters_params=params,
    )
    return StatusCodeMatrix(**raw)


@router.get(
    "/{session_id}/health-scores",
    response_model=PageHealthScores,
    summary="F5B-8 — score 0-100 par URL (5 criteres). Trie par score, paginate.",
)
async def health_scores(
    page_params: PaginationParams = Depends(pagination),
    sort_dir: str = Query(default="desc", pattern=r"^(asc|desc)$"),
    cap: int = Query(default=10000, ge=100, le=100000),
    session_id: str = Depends(validated_session_id),
) -> PageHealthScores:
    _ensure_processed(session_id)
    raw = aggregator_viz.page_health_scores(
        session_id,
        limit=page_params.limit,
        offset=page_params.offset,
        sort_dir=sort_dir,
        cap=cap,
    )
    return PageHealthScores(**raw)


@router.get(
    "/{session_id}/report",
    summary="Phase G — rapport agence Markdown (audit complet)",
    description=(
        "Génère un rapport text/markdown reprenant les KPIs principaux "
        "(stats, bots, status codes, waste, top URLs, sitemap, crawl x logs, "
        "GSC, insights). Réponse `text/markdown; charset=utf-8` avec "
        "`Content-Disposition: attachment` quand `download=1`."
    ),
)
async def report(
    download: int = Query(default=0, ge=0, le=1),
    bot_family: BotFamilyParam = "googlebot",
    segment: SegmentFilters = Depends(segment_filters_query),
    filters: UrlFilters = Depends(url_filters_query),
    session_id: str = Depends(validated_session_id),
) -> Response:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")
    clause, params = _segment_clause(
        filters,
        bot_family=None,
        segment=segment,
    )
    sitemap_clause, sitemap_params = build_url_clause(filters)
    segment_parts: list[str] = []
    if bot_family != "googlebot":
        segment_parts.append(f"bot={bot_family}")
    if clause:
        segment_parts.append("filtres segment actifs")
    body = render_markdown_report(
        session_id,
        bot_family=bot_family,
        filters_clause=clause,
        filters_params=params,
        sitemap_filters_clause=sitemap_clause,
        sitemap_filters_params=sitemap_params,
        segment_label=", ".join(segment_parts) if segment_parts else None,
    )
    from fastapi import Response

    headers: dict[str, str] = {}
    if download:
        slug = s.label.replace("/", "-").replace(" ", "_")[:40] or "session"
        headers["Content-Disposition"] = f'attachment; filename="report_{slug}.md"'
    return Response(
        content=body,
        media_type="text/markdown; charset=utf-8",
        headers=headers,
    )


@router.get(
    "/{session_id}/report.html",
    summary="Phase 6.6 — rapport de session imprimable (HTML → PDF)",
    description=(
        "Document HTML autonome (CSS inline, @media print) : synthèse "
        "exécutive KPIs / bots / gaspillage / status / top URLs / "
        "complétude. Pensé pour « Imprimer → Enregistrer en PDF ». "
        "`?download=1` force le téléchargement du .html."
    ),
)
async def report_html(
    download: int = Query(default=0, ge=0, le=1),
    session_id: str = Depends(validated_session_id),
) -> Response:
    _ensure_processed(session_id)
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")
    from logs_analyzer.services.report_html import render_html_report

    body = render_html_report(session_id)
    from fastapi import Response

    headers: dict[str, str] = {}
    if download:
        slug = s.label.replace("/", "-").replace(" ", "_")[:40] or "session"
        headers["Content-Disposition"] = f'attachment; filename="report_{slug}.html"'
    return Response(
        content=body,
        media_type="text/html; charset=utf-8",
        headers=headers,
    )


class ReportEmailRequest(BaseModel):
    """Body de POST /sessions/{id}/report/email."""

    to: str = Field(..., min_length=3, max_length=254)
    subject: str | None = Field(default=None, max_length=200)


class ReportEmailResponse(BaseModel):
    sent: bool
    to: str
    from_: str = Field(serialization_alias="from")


@router.post(
    "/{session_id}/report/email",
    response_model=ReportEmailResponse,
    dependencies=[Depends(require_role("editor", "admin"))],
    summary="Phase 6.6 — diffuse le rapport de session par e-mail (SMTP).",
)
async def report_email(
    body: ReportEmailRequest,
    session_id: str = Depends(validated_session_id),
) -> ReportEmailResponse:
    _ensure_processed(session_id)
    from logs_analyzer.services.email_report import (
        EmailError,
        EmailNotConfigured,
        send_report_email,
    )

    try:
        sender = send_report_email(session_id, body.to, subject=body.subject)
    except EmailError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except EmailNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=502, detail=f"SMTP delivery failed: {exc}") from exc

    audit.record(
        action="session.report_email",
        target_type="session",
        target_id=session_id,
        # Destinataire non journalisé en clair.
        payload={"subject": body.subject},
    )
    return ReportEmailResponse(sent=True, to=body.to.strip(), from_=sender)


class ReportShareRequest(BaseModel):
    """Body de POST /sessions/{id}/report/share."""

    ttl_days: int | None = Field(default=30, ge=1, le=365)


class ReportShareResponse(BaseModel):
    id: str
    url: str
    created_at: str
    expires_at: str | None = None


@router.post(
    "/{session_id}/report/share",
    response_model=ReportShareResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role("viewer", "editor", "admin"))],
    summary="Phase 6.6 — crée un lien court (snapshot figé + expiration).",
)
async def report_share_create(
    body: ReportShareRequest,
    session_id: str = Depends(validated_session_id),
) -> ReportShareResponse:
    _ensure_processed(session_id)
    from logs_analyzer.services.shared_report import SharedReportError, create_share

    try:
        share = create_share(
            session_id,
            ttl_days=body.ttl_days,
            created_by=audit.current_actor.get(),
        )
    except SharedReportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit.record(
        action="session.report_share",
        target_type="session",
        target_id=session_id,
        payload={"share_id": share["id"], "expires_at": share["expires_at"]},
    )
    return ReportShareResponse(
        id=share["id"],
        url=f"/api/v1/sessions/{session_id}/report/shared/{share['id']}",
        created_at=share["created_at"],
        expires_at=share["expires_at"],
    )


@router.get(
    "/{session_id}/report/shared/{token}",
    summary="Phase 6.6 — résout un lien court : rendu HTML figé.",
)
async def report_share_resolve(
    token: str,
    session_id: str = Depends(validated_session_id),
) -> Response:
    from logs_analyzer.services.shared_report import (
        SharedReportExpired,
        resolve_share,
    )

    try:
        html = resolve_share(session_id, token)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"shared report not found: {token}") from exc
    except SharedReportExpired as exc:
        raise HTTPException(status_code=410, detail=f"shared report expired: {token}") from exc
    from fastapi import Response

    return Response(content=html, media_type="text/html; charset=utf-8")


@router.delete(
    "/{session_id}/report/shared/{token}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_role("editor", "admin"))],
    summary="Phase 6.6 — révoque un lien court de partage.",
)
async def report_share_revoke(
    token: str,
    session_id: str = Depends(validated_session_id),
) -> None:
    from logs_analyzer.services.shared_report import revoke_share

    if not revoke_share(session_id, token):
        raise HTTPException(status_code=404, detail=f"shared report not found: {token}")
    audit.record(
        action="session.report_share_revoke",
        target_type="session",
        target_id=session_id,
        payload={"share_id": token},
    )
