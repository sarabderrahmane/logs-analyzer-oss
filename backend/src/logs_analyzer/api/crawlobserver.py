"""Router /sessions/{id}/crawlobserver/* — Phase A.

Permet d'importer un export CrawlObserver (.jsonl[.gz]) dans la session
DuckDB courante et d'exposer les croisements logs x crawl.

Endpoints :
- ``POST   /import``               — upload + ingestion JSONL gzip.
- ``GET    /imports``              — liste des imports déjà associés.
- ``POST   /enrich-from-crawl``    — propage indexable/canonical/depth sur log_hits.
- ``GET    /coverage``             — KPI URLs logs/crawl/sitemap.
- ``GET    /depth-vs-bot``         — distribution depth x hits bot.
- ``GET    /pagerank-vs-bot``      — buckets pagerank x hits bot.
- ``GET    /indexability-waste``   — pages non-indexables avec hits bot.
- ``GET    /canonical-waste``      — canonical non-self avec hits bot.
- ``GET    /status-waste``         — hits bot par crawl status.
- ``GET    /orphans/crawl``        — pages crawlées non vues dans logs.
- ``GET    /orphans/logs``         — URLs vues mais absentes du crawl.
- ``GET    /templates``            — ratio crawl_urls/hits par template.
"""

from __future__ import annotations

import uuid
from pathlib import Path as PathLib
from typing import Any

import structlog
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status

from logs_analyzer import aggregator_crawl, audit, metadata
from logs_analyzer.api._dependencies import principal_has_scope, validated_session_id
from logs_analyzer.api._openapi import responses_404_409_422
from logs_analyzer.api._rbac import require_role, require_scope
from logs_analyzer.config import get_settings, upload_staging_dir
from logs_analyzer.middleware.auth import request_principal
from logs_analyzer.schemas.crawl import (
    CanonicalWasteRow,
    CoverageResponse,
    CrawlEnrichResult,
    CrawlImportResponse,
    CrawlImportRow,
    CrawlOrphanRow,
    DepthBucket,
    IndexabilityWasteRow,
    LogOrphanRow,
    PagerankBucket,
    RemoteCrawlRequest,
    RemoteCrawlResponse,
    RemoteHealth,
    RemoteImportRequest,
    RemoteSessionRow,
    RemoteSessionsResponse,
    StatusWasteRow,
    TemplateRatioRow,
)
from logs_analyzer.services.crawlobserver_client import (
    CrawlObserverClient,
    CrawlObserverClientError,
    CrawlObserverNotConfiguredError,
)
from logs_analyzer.services.crawlobserver_import import (
    import_crawlobserver_export,
    list_imports,
)
from logs_analyzer.services.url_safety import is_url_blocked
from logs_analyzer.storage import db_exists, enrich_log_hits_from_crawl

log = structlog.get_logger()


router = APIRouter(
    prefix="/sessions/{session_id}/crawlobserver",
    tags=["crawlobserver"],
    responses=responses_404_409_422,
)


def _refresh_insights(session_id: str, *, source: str) -> None:
    try:
        from logs_analyzer.insights import run_engine

        items = run_engine(session_id)
        log.info(
            "crawlobserver.insights_refreshed",
            session_id=session_id,
            source=source,
            insights_count=len(items),
        )
    except Exception as exc:
        log.warning(
            "crawlobserver.insights_refresh_failed",
            session_id=session_id,
            source=source,
            error=str(exc),
        )


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------


@router.post(
    "/import",
    response_model=CrawlImportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Importe un export CrawlObserver (.jsonl[.gz])",
    description=(
        "Streame le fichier ligne par ligne, batch insert dans les tables "
        "``crawl_*``. Avec ``replace_existing=true`` (default), purge tout "
        "import précédent. Aucun chargement complet en mémoire."
    ),
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def upload_import(
    file: UploadFile = File(...),
    label: str | None = Query(default=None, max_length=200),
    external_session_id: str | None = Query(default=None, max_length=200),
    replace_existing: bool = Query(default=True),
    enrich_logs: bool = Query(
        default=True,
        description=(
            "Si vrai, enchaîne ``enrich_log_hits_from_crawl`` après l'import "
            "pour propager indexable/canonical/depth sur ``log_hits``."
        ),
    ),
    session_id: str = Depends(validated_session_id),
) -> CrawlImportResponse:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")

    settings = get_settings()
    file_name = file.filename or "crawl.jsonl.gz"
    suffix = "".join(PathLib(file_name).suffixes) or ".jsonl"

    staging = upload_staging_dir()
    staged_path = staging / f"{session_id}_co_{uuid.uuid4()}{suffix}"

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
                out.write(chunk)
    except HTTPException:
        staged_path.unlink(missing_ok=True)
        raise
    except OSError as exc:
        staged_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"cannot write upload: {exc}") from exc

    try:
        result = import_crawlobserver_export(
            log_session_id=session_id,
            file_path=staged_path,
            label=label,
            external_session_id=external_session_id,
            replace_existing=replace_existing,
        )
        if enrich_logs and result.pages > 0:
            try:
                enrich_log_hits_from_crawl(session_id, import_id=result.import_id)
            except Exception as enrich_exc:
                log.warning(
                    "crawlobserver.enrich_failed",
                    session_id=session_id,
                    error=str(enrich_exc),
                )
    finally:
        staged_path.unlink(missing_ok=True)

    audit.record(
        action="crawlobserver.import",
        target_type="session",
        target_id=session_id,
        payload={
            "import_id": result.import_id,
            "pages": result.pages,
            "links": result.links,
            "file_name": file_name,
            "size_bytes": size,
        },
    )

    _refresh_insights(session_id, source="import")
    return CrawlImportResponse(**result.to_dict())


@router.get(
    "/imports",
    response_model=list[CrawlImportRow],
    summary="Liste des imports CrawlObserver associés à la session",
)
async def get_imports(
    session_id: str = Depends(validated_session_id),
) -> list[CrawlImportRow]:
    if not db_exists(session_id):
        return []
    rows = list_imports(session_id)
    return [CrawlImportRow(**_row_serialize(r)) for r in rows]


@router.post(
    "/import-from-remote",
    response_model=CrawlImportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Importe une session distante CrawlObserver via son API",
    description=(
        "Télécharge l'export gzip de la session ``remote_session_id`` "
        "depuis l'instance CrawlObserver configurée, puis l'importe dans "
        "la session courante. Streame le téléchargement vers un fichier "
        "temporaire pour ne jamais dépasser la mémoire."
    ),
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def import_from_remote(
    payload: RemoteImportRequest,
    session_id: str = Depends(validated_session_id),
) -> CrawlImportResponse:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")

    try:
        client = CrawlObserverClient()
    except CrawlObserverNotConfiguredError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    staging = upload_staging_dir()
    staged_path = staging / f"{session_id}_co_remote_{uuid.uuid4()}.jsonl.gz"
    try:
        try:
            await client.download_export(
                payload.remote_session_id,
                staged_path,
                include_html=payload.include_html,
            )
        except CrawlObserverClientError as exc:
            code = exc.status_code or 502
            raise HTTPException(status_code=code, detail=str(exc)) from exc

        result = import_crawlobserver_export(
            log_session_id=session_id,
            file_path=staged_path,
            label=payload.label,
            external_session_id=payload.remote_session_id,
            replace_existing=payload.replace_existing,
        )
        if payload.enrich_logs and result.pages > 0:
            try:
                enrich_log_hits_from_crawl(session_id, import_id=result.import_id)
            except Exception as enrich_exc:
                log.warning(
                    "crawlobserver.enrich_failed",
                    session_id=session_id,
                    error=str(enrich_exc),
                )
    finally:
        staged_path.unlink(missing_ok=True)

    audit.record(
        action="crawlobserver.import_from_remote",
        target_type="session",
        target_id=session_id,
        payload={
            "remote_session_id": payload.remote_session_id,
            "import_id": result.import_id,
            "pages": result.pages,
            "links": result.links,
        },
    )
    _refresh_insights(session_id, source="remote_import")
    return CrawlImportResponse(**result.to_dict())


@router.post(
    "/enrich-from-crawl",
    response_model=CrawlEnrichResult,
    summary="Propage indexable/canonical/depth depuis crawl_pages vers log_hits",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def enrich_from_crawl(
    import_id: str | None = Query(default=None),
    session_id: str = Depends(validated_session_id),
) -> CrawlEnrichResult:
    if not db_exists(session_id):
        raise HTTPException(status_code=404, detail="session has no data")
    n = enrich_log_hits_from_crawl(session_id, import_id=import_id)
    _refresh_insights(session_id, source="enrich")
    return CrawlEnrichResult(pages_used=n)


# ---------------------------------------------------------------------------
# Coverage / analytics
# ---------------------------------------------------------------------------


def _bot_param(value: str | None) -> str | None:
    if value is None:
        return None
    v = value.strip().lower()
    if not v or v == "all":
        return None
    return v


@router.get(
    "/coverage",
    response_model=CoverageResponse,
    summary="URLs logs/crawl/sitemap : couverture et croisements",
)
async def coverage(
    bot_family: str | None = Query(default="googlebot"),
    session_id: str = Depends(validated_session_id),
) -> CoverageResponse:
    data = aggregator_crawl.crawl_logs_coverage(session_id, bot_family=_bot_param(bot_family))
    return CoverageResponse(**data) if data else CoverageResponse()


@router.get(
    "/depth-vs-bot",
    response_model=list[DepthBucket],
    summary="Distribution profondeur (depth) x hits bot",
)
async def depth_vs_bot(
    bot_family: str | None = Query(default="googlebot"),
    session_id: str = Depends(validated_session_id),
) -> list[DepthBucket]:
    rows = aggregator_crawl.depth_vs_bot_hits(session_id, bot_family=_bot_param(bot_family))
    return [DepthBucket(**r) for r in rows]


@router.get(
    "/pagerank-vs-bot",
    response_model=list[PagerankBucket],
    summary="Buckets PageRank x hits bot",
)
async def pagerank_vs_bot(
    bot_family: str | None = Query(default="googlebot"),
    buckets: int = Query(default=10, ge=2, le=50),
    session_id: str = Depends(validated_session_id),
) -> list[PagerankBucket]:
    rows = aggregator_crawl.pagerank_vs_bot_hits(
        session_id, bot_family=_bot_param(bot_family), buckets=buckets
    )
    return [PagerankBucket(**r) for r in rows]


@router.get(
    "/indexability-waste",
    response_model=list[IndexabilityWasteRow],
    summary="Pages non-indexables avec hits bot (waste)",
)
async def indexability_waste(
    bot_family: str | None = Query(default="googlebot"),
    limit: int = Query(default=200, ge=1, le=5000),
    session_id: str = Depends(validated_session_id),
) -> list[IndexabilityWasteRow]:
    rows = aggregator_crawl.indexability_waste(
        session_id, bot_family=_bot_param(bot_family), limit=limit
    )
    return [IndexabilityWasteRow(**r) for r in rows]


@router.get(
    "/canonical-waste",
    response_model=list[CanonicalWasteRow],
    summary="Pages canonical non-self avec hits bot",
)
async def canonical_waste(
    bot_family: str | None = Query(default="googlebot"),
    limit: int = Query(default=200, ge=1, le=5000),
    session_id: str = Depends(validated_session_id),
) -> list[CanonicalWasteRow]:
    rows = aggregator_crawl.canonical_waste(
        session_id, bot_family=_bot_param(bot_family), limit=limit
    )
    return [CanonicalWasteRow(**r) for r in rows]


@router.get(
    "/status-waste",
    response_model=list[StatusWasteRow],
    summary="Hits bot par crawl status (3xx/4xx/5xx)",
)
async def status_waste(
    bot_family: str | None = Query(default="googlebot"),
    session_id: str = Depends(validated_session_id),
) -> list[StatusWasteRow]:
    rows = aggregator_crawl.status_waste_by_crawl_status(
        session_id, bot_family=_bot_param(bot_family)
    )
    return [StatusWasteRow(**r) for r in rows]


@router.get(
    "/orphans/crawl",
    response_model=list[CrawlOrphanRow],
    summary="Pages crawl absentes des logs bot",
)
async def crawl_orphans(
    bot_family: str | None = Query(default="googlebot"),
    limit: int = Query(default=200, ge=1, le=5000),
    session_id: str = Depends(validated_session_id),
) -> list[CrawlOrphanRow]:
    rows = aggregator_crawl.crawl_orphans(
        session_id, bot_family=_bot_param(bot_family), limit=limit
    )
    return [CrawlOrphanRow(**r) for r in rows]


@router.get(
    "/orphans/logs",
    response_model=list[LogOrphanRow],
    summary="URLs vues dans logs mais absentes du crawl",
)
async def log_orphans(
    bot_family: str | None = Query(default="googlebot"),
    limit: int = Query(default=200, ge=1, le=5000),
    session_id: str = Depends(validated_session_id),
) -> list[LogOrphanRow]:
    rows = aggregator_crawl.log_orphans(session_id, bot_family=_bot_param(bot_family), limit=limit)
    return [LogOrphanRow(**r) for r in rows]


@router.get(
    "/templates",
    response_model=list[TemplateRatioRow],
    summary="Ratio crawl_urls/hits par template (depuis log_hits.page_template)",
)
async def templates_ratio(
    bot_family: str | None = Query(default="googlebot"),
    session_id: str = Depends(validated_session_id),
) -> list[TemplateRatioRow]:
    rows = aggregator_crawl.template_crawl_ratio(session_id, bot_family=_bot_param(bot_family))
    return [TemplateRatioRow(**r) for r in rows]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _row_serialize(row: dict[str, Any]) -> dict[str, Any]:
    """Coerce les UUID et datetime DuckDB en str/datetime python."""
    out = dict(row)
    if "id" in out and out["id"] is not None:
        out["id"] = str(out["id"])
    return out


# ---------------------------------------------------------------------------
# Phase C — endpoints globaux (non scopés à une session locale)
# ---------------------------------------------------------------------------


remote_router = APIRouter(
    prefix="/crawlobserver/remote",
    tags=["crawlobserver"],
)


@remote_router.get(
    "/health",
    response_model=RemoteHealth,
    summary="Vérifie la joignabilité de l'instance CrawlObserver configurée",
)
async def remote_health(request: Request) -> RemoteHealth:
    _ensure_crawlobserver_scope(request, "crawlobserver:read")
    try:
        client = CrawlObserverClient()
    except CrawlObserverNotConfiguredError as exc:
        return RemoteHealth(base_url="", reachable=False, detail=str(exc))
    try:
        await client.health()
        return RemoteHealth(base_url=client.base_url, reachable=True)
    except CrawlObserverClientError as exc:
        return RemoteHealth(base_url=client.base_url, reachable=False, detail=str(exc))


@remote_router.get(
    "/sessions",
    response_model=RemoteSessionsResponse,
    summary="Liste les sessions distantes CrawlObserver",
)
async def remote_sessions(
    request: Request,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    project_id: str | None = Query(default=None),
    search: str | None = Query(default=None),
) -> RemoteSessionsResponse:
    project_id = _remote_project_id(request, project_id, "crawlobserver:read")
    try:
        client = CrawlObserverClient()
    except CrawlObserverNotConfiguredError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    try:
        items, total = await client.list_sessions(
            limit=limit, offset=offset, project_id=project_id, search=search
        )
    except CrawlObserverClientError as exc:
        code = exc.status_code or 502
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    return RemoteSessionsResponse(
        items=[RemoteSessionRow(**s.to_dict()) for s in items],
        total=total,
    )


@remote_router.post(
    "/crawl",
    response_model=RemoteCrawlResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Déclenche un crawl distant sur l'instance CrawlObserver",
    dependencies=[Depends(require_scope("crawlobserver:write"))],
)
async def remote_crawl(request: Request, payload: RemoteCrawlRequest) -> RemoteCrawlResponse:
    project_id = _remote_project_id(request, payload.project_id, "crawlobserver:write")
    refused_seed = next((seed for seed in payload.seeds if is_url_blocked(seed)), None)
    if refused_seed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"seed URL refused by SSRF guard: {refused_seed}",
        )
    try:
        client = CrawlObserverClient()
    except CrawlObserverNotConfiguredError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    body = payload.model_dump(exclude_none=True)
    if project_id is not None:
        body["project_id"] = project_id
    # UA Googlebot par défaut (prerender des sites full-JS) — l'appelant
    # peut toujours forcer un autre user_agent explicitement.
    body.setdefault("user_agent", get_settings().crawlobserver_user_agent)
    try:
        data = await client.start_crawl(body)
    except CrawlObserverClientError as exc:
        code = exc.status_code or 502
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    return RemoteCrawlResponse(
        session_id=str(data.get("session_id", "")),
        status=str(data.get("status", "started")),
    )


def _ensure_crawlobserver_scope(
    request: Request,
    required_scope: str,
) -> dict[str, Any] | None:
    principal = request_principal(request)
    if principal is None or principal.get("kind") == "static_api_key":
        return principal
    if not principal_has_scope(principal, required_scope):
        raise HTTPException(status_code=403, detail=f"missing scope: {required_scope}")
    return principal


def _remote_project_id(
    request: Request,
    requested_project_id: str | None,
    required_scope: str,
) -> str | None:
    principal = _ensure_crawlobserver_scope(request, required_scope)
    if principal is None or principal.get("kind") == "static_api_key":
        return requested_project_id

    principal_project_id = str(principal.get("project_id") or "")
    if not principal_project_id:
        raise HTTPException(status_code=403, detail="project-scoped API key required")
    if requested_project_id and requested_project_id != principal_project_id:
        raise HTTPException(status_code=404, detail=f"project not found: {requested_project_id}")
    return principal_project_id
