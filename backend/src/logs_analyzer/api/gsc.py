"""Router /sessions/{id}/gsc — Phase E.

Endpoints :
- ``POST   /import``                — upload CSV (Pages ou Queries) GSC.
- ``GET    /imports``               — liste des imports.
- ``GET    /overlap``               — URLs GSC vs logs vs crawl.
- ``GET    /pages-no-crawl``        — pages avec impressions, pas de crawl bot.
- ``GET    /pages-no-clicks``       — pages crawlées mais 0 clic GSC.
- ``GET    /high-pr-low-impressions`` — PR fort, impressions faibles.
- ``GET    /top-queries``           — top requêtes par clics/impressions.
"""

from __future__ import annotations

import uuid
from pathlib import Path as PathLib

import structlog
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from logs_analyzer import aggregator_gsc, audit, metadata
from logs_analyzer.api._dependencies import validated_session_id
from logs_analyzer.api._openapi import responses_404_409_422
from logs_analyzer.api._rbac import require_role
from logs_analyzer.config import get_settings, upload_staging_dir
from logs_analyzer.schemas.gsc import (
    GscHighPrLowImpressionsRow,
    GscImportResponse,
    GscImportRow,
    GscNoClicksRow,
    GscNoCrawlRow,
    GscOverlap,
    GscQueryRow,
    GscSeoImpactSummary,
)
from logs_analyzer.services.google_credentials import (
    GoogleNotAuthorizedError,
    GoogleNotConfiguredError,
)
from logs_analyzer.services.gsc_import import (
    import_gsc_csv,
    list_gsc_imports,
)
from logs_analyzer.services.gsc_sync import (
    list_properties as gsc_list_properties,
)
from logs_analyzer.services.gsc_sync import (
    sync_property as gsc_sync_property,
)

log = structlog.get_logger()


router = APIRouter(
    prefix="/sessions/{session_id}/gsc",
    tags=["gsc"],
    responses=responses_404_409_422,
)


def _refresh_insights(session_id: str, *, source: str) -> None:
    try:
        from logs_analyzer.insights import run_engine

        items = run_engine(session_id)
        log.info(
            "gsc.insights_refreshed",
            session_id=session_id,
            source=source,
            insights_count=len(items),
        )
    except Exception as exc:
        log.warning(
            "gsc.insights_refresh_failed",
            session_id=session_id,
            source=source,
            error=str(exc),
        )


@router.post(
    "/import",
    response_model=GscImportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Importe un export CSV GSC (Pages ou Queries)",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def upload_import(
    file: UploadFile = File(...),
    label: str | None = Query(default=None, max_length=200),
    session_id: str = Depends(validated_session_id),
) -> GscImportResponse:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")

    settings = get_settings()
    file_name = file.filename or "gsc.csv"
    suffix = PathLib(file_name).suffix or ".csv"

    staging = upload_staging_dir()
    staged_path = staging / f"{session_id}_gsc_{uuid.uuid4()}{suffix}"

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
        result = import_gsc_csv(
            log_session_id=session_id,
            file_path=staged_path,
            label=label,
            file_name=file_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        staged_path.unlink(missing_ok=True)

    audit.record(
        action="gsc.import",
        target_type="session",
        target_id=session_id,
        payload={
            "import_id": result.import_id,
            "kind": result.kind,
            "rows": result.rows,
            "file_name": file_name,
        },
    )
    _refresh_insights(session_id, source="import")
    return GscImportResponse(**result.to_dict())


@router.get(
    "/imports",
    response_model=list[GscImportRow],
    summary="Liste les imports GSC associés à la session",
)
async def get_imports(
    session_id: str = Depends(validated_session_id),
) -> list[GscImportRow]:
    rows = list_gsc_imports(session_id)
    return [GscImportRow(**r) for r in rows]


# ============================================================================
# Phase 2 — Service Account API sync
# ============================================================================


@router.get(
    "/properties",
    summary="Liste les proprietes GSC accessibles au Service Account",
    description=(
        "Retourne ``[{siteUrl, permissionLevel}, ...]`` — les valeurs de "
        "``siteUrl`` (ex ``sc-domain:example.com``) sont a passer a "
        "``POST /connect``. Si la liste est vide, c'est que le SA n'est "
        "autorise sur aucune propriete : ajoute-le manuellement dans "
        "Search Console > Settings > Users."
    ),
)
async def list_properties(
    session_id: str = Depends(validated_session_id),
) -> dict[str, object]:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")
    try:
        items = gsc_list_properties()
    except GoogleNotConfiguredError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"items": items, "selected": s.gsc_property}


@router.post(
    "/connect",
    summary="Lie une propriete GSC a la session",
    description=(
        "Body JSON ``{property: 'sc-domain:example.com'}``. Persiste la "
        "valeur sur la session pour que ``POST /sync`` puisse la reutiliser."
    ),
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def connect_property(
    payload: dict[str, str],
    session_id: str = Depends(validated_session_id),
) -> dict[str, object]:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")
    prop = (payload.get("property") or "").strip()
    if not prop:
        raise HTTPException(status_code=422, detail="property required")
    metadata.update_session(session_id, gsc_property=prop)
    audit.record(
        action="gsc.connect",
        target_type="session",
        target_id=session_id,
        payload={"property": prop},
    )
    return {"property": prop, "session_id": session_id}


@router.post(
    "/sync",
    response_model=GscImportResponse,
    summary="Pull GSC via Service Account (alternative au CSV upload)",
    description=(
        "Pull pages + queries depuis l'API Search Analytics pour la propriete "
        "liee a la session (cf ``POST /connect``). Cree 2 imports "
        "(``kind=pages`` et ``kind=queries``) avec ``source='api'``. "
        "Defaut periode = 30 derniers jours."
    ),
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def sync_from_api(
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    session_id: str = Depends(validated_session_id),
) -> GscImportResponse:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")
    if not s.gsc_property:
        raise HTTPException(
            status_code=409,
            detail="No GSC property linked. POST /sessions/{id}/gsc/connect first.",
        )
    try:
        result = gsc_sync_property(
            log_session_id=session_id,
            site_url=s.gsc_property,
            date_from=date_from,
            date_to=date_to,
        )
    except GoogleNotConfiguredError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except GoogleNotAuthorizedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    audit.record(
        action="gsc.sync",
        target_type="session",
        target_id=session_id,
        payload={
            "property": s.gsc_property,
            "date_from": result.date_from,
            "date_to": result.date_to,
            "pages_rows": result.pages_rows,
            "queries_rows": result.queries_rows,
        },
    )
    _refresh_insights(session_id, source="sync")
    # On reutilise GscImportResponse pour homogeneiser : on met les ids combines
    # en kind="api" (informatif) et la somme des rows.
    return GscImportResponse(
        import_id=result.pages_import_id or result.queries_import_id or "",
        kind="api",
        rows=result.pages_rows + result.queries_rows,
        duration_ms=result.duration_ms,
        invalid_rows=0,
        warnings=result.warnings,
        file_name=f"GSC API {result.date_from} → {result.date_to}",
    )


@router.get(
    "/overlap",
    response_model=GscOverlap,
    summary="URLs GSC vs logs vs crawl (couverture croisée)",
)
async def get_overlap(
    bot_family: str | None = Query(default="googlebot"),
    session_id: str = Depends(validated_session_id),
) -> GscOverlap:
    data = aggregator_gsc.gsc_overlap(session_id, bot_family=_bot_param(bot_family))
    return GscOverlap(**data) if data else GscOverlap()


@router.get(
    "/pages-no-crawl",
    response_model=list[GscNoCrawlRow],
    summary="Pages avec impressions GSC mais pas de crawl bot",
)
async def get_pages_no_crawl(
    bot_family: str | None = Query(default="googlebot"),
    limit: int = Query(default=100, ge=1, le=2000),
    min_impressions: int = Query(default=10, ge=0),
    session_id: str = Depends(validated_session_id),
) -> list[GscNoCrawlRow]:
    rows = aggregator_gsc.pages_with_impressions_no_crawl(
        session_id,
        bot_family=_bot_param(bot_family),
        limit=limit,
        min_impressions=min_impressions,
    )
    return [GscNoCrawlRow(**r) for r in rows]


@router.get(
    "/pages-no-clicks",
    response_model=list[GscNoClicksRow],
    summary="Pages crawlées par le bot mais 0 clic GSC",
)
async def get_pages_no_clicks(
    bot_family: str | None = Query(default="googlebot"),
    limit: int = Query(default=100, ge=1, le=2000),
    min_bot_hits: int = Query(default=1, ge=1),
    session_id: str = Depends(validated_session_id),
) -> list[GscNoClicksRow]:
    rows = aggregator_gsc.pages_crawled_no_clicks(
        session_id,
        bot_family=_bot_param(bot_family),
        limit=limit,
        min_bot_hits=min_bot_hits,
    )
    return [GscNoClicksRow(**r) for r in rows]


@router.get(
    "/high-pr-low-impressions",
    response_model=list[GscHighPrLowImpressionsRow],
    summary="Pages PageRank fort mais impressions faibles",
)
async def get_high_pr_low_impressions(
    pagerank_quantile: float = Query(default=0.7, ge=0.0, le=1.0),
    max_impressions: int = Query(default=10, ge=0),
    limit: int = Query(default=100, ge=1, le=2000),
    session_id: str = Depends(validated_session_id),
) -> list[GscHighPrLowImpressionsRow]:
    rows = aggregator_gsc.high_pagerank_low_impressions(
        session_id,
        pagerank_quantile=pagerank_quantile,
        max_impressions=max_impressions,
        limit=limit,
    )
    return [GscHighPrLowImpressionsRow(**r) for r in rows]


@router.get(
    "/seo-impact",
    response_model=GscSeoImpactSummary,
    summary="T-B-51 — KPI consolide logs x GSC (wasted crawl + clics totaux).",
    description=(
        "Resume en un appel : sur les URLs vues par ``bot_family`` dans les "
        "logs, combien recoivent au moins 1 clic GSC, combien sont du "
        "'wasted crawl' (bot insiste, 0 clic), totaux clicks/impressions. "
        "``wasted_crawl_ratio`` est ``null`` si aucune URL n'a ete crawlee."
    ),
)
async def get_seo_impact(
    bot_family: str | None = Query(default="googlebot"),
    session_id: str = Depends(validated_session_id),
) -> GscSeoImpactSummary:
    data = aggregator_gsc.seo_impact_summary(session_id, bot_family=_bot_param(bot_family))
    return GscSeoImpactSummary(**data)


@router.get(
    "/top-queries",
    response_model=list[GscQueryRow],
    summary="Top requêtes GSC par clics ou impressions",
)
async def get_top_queries(
    sort: str = Query(default="clicks", pattern=r"^(clicks|impressions)$"),
    limit: int = Query(default=100, ge=1, le=2000),
    session_id: str = Depends(validated_session_id),
) -> list[GscQueryRow]:
    rows = aggregator_gsc.top_queries(session_id, sort=sort, limit=limit)
    return [GscQueryRow(**r) for r in rows]


def _bot_param(value: str | None) -> str | None:
    if value is None:
        return None
    v = value.strip().lower()
    if not v or v == "all":
        return None
    return v
