"""Phase 3 — endpoints `/sessions/{id}/ai-bots/*` et `/sessions/{id}/geo-score`.

Centralise les endpoints liés à la differentiation IA :

- T-B-39 ``/coverage``
- T-B-40 ``/compliance``
- T-B-41 ``/timeline``
- T-B-42 ``/spoof-radar``
- EXT-5  ``/geo-score`` (dans le même fichier mais préfixe différent)
"""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from logs_analyzer import aggregator_ai, metadata
from logs_analyzer.api._dependencies import validated_session_id
from logs_analyzer.api._openapi import responses_404_409_422
from logs_analyzer.api._rbac import require_scope
from logs_analyzer.schemas.ai_bots import (
    AiComplianceResponse,
    AiComplianceRow,
    AiCoverageResponse,
    AiFamilyCoverage,
    AiTimelinePoint,
    AiTopTemplate,
    GeoScoreResponse,
    GeoTopUrl,
    SpoofRadarResponse,
    SpoofSuspect,
)
from logs_analyzer.services import spoof_detector

router = APIRouter(
    prefix="/sessions",
    tags=["ai-bots"],
    responses=responses_404_409_422,
)


def _ensure_processed(session_id: str) -> None:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")
    if s.status != "processed":
        raise HTTPException(
            status_code=409,
            detail=f"session status = '{s.status}' (upload requis)",
        )


# ---------------------------------------------------------------------------
# T-B-39 — coverage
# ---------------------------------------------------------------------------


@router.get(
    "/{session_id}/ai-bots/coverage",
    response_model=AiCoverageResponse,
    summary="T-B-39 — pour chaque famille IA : url_count, hits, ratio vs Googlebot, top templates.",
)
async def ai_coverage(
    top_templates: int = Query(default=10, ge=1, le=50),
    session_id: str = Depends(validated_session_id),
) -> AiCoverageResponse:
    _ensure_processed(session_id)
    raw = aggregator_ai.ai_coverage(session_id, top_templates=top_templates)
    families = [
        AiFamilyCoverage(
            family=f["family"],
            hits=f["hits"],
            url_count=f["url_count"],
            ratio_vs_googlebot=f["ratio_vs_googlebot"],
            last_hit=f["last_hit"],
            top_templates=[AiTopTemplate(**t) for t in f["top_templates"]],
        )
        for f in raw["families"]
    ]
    return AiCoverageResponse(
        families=families,
        googlebot_hits=raw["googlebot_hits"],
        total_ai_hits=raw["total_ai_hits"],
    )


# ---------------------------------------------------------------------------
# T-B-41 — timeline
# ---------------------------------------------------------------------------


@router.get(
    "/{session_id}/ai-bots/timeline",
    response_model=list[AiTimelinePoint],
    summary="T-B-41 — pivot date × ai_family.",
)
async def ai_timeline(
    bucket: str = Query(default="day", pattern=r"^(day|hour)$"),
    session_id: str = Depends(validated_session_id),
) -> list[AiTimelinePoint]:
    _ensure_processed(session_id)
    rows = aggregator_ai.ai_timeline(session_id, bucket=bucket)
    return [AiTimelinePoint(**r) for r in rows]


# ---------------------------------------------------------------------------
# T-B-40 — compliance robots.txt
# ---------------------------------------------------------------------------


class AiComplianceRequest(BaseModel):
    """Body de POST /sessions/{id}/ai-bots/compliance.

    Au choix : ``robots_url`` (le serveur fetch en HTTP) OU ``robots_content``
    (le client a déjà téléchargé). Si les deux sont fournis, ``robots_content``
    gagne.
    """

    robots_url: str | None = Field(default=None, description="URL d'un robots.txt à fetcher.")
    robots_content: str | None = Field(
        default=None,
        max_length=10_000_000,
        description="Contenu brut robots.txt (alternatif a robots_url).",
    )
    sample_size: int = Field(default=10, ge=1, le=100)


@router.post(
    "/{session_id}/ai-bots/compliance",
    response_model=AiComplianceResponse,
    summary=(
        "T-B-40 — pour chaque famille IA, compte les hits sur des URLs Disallow "
        "selon le robots.txt fourni (URL ou contenu)."
    ),
    # POST utilisé comme "query avec body" : analyse read-only, session-scoped.
    dependencies=[Depends(require_scope("session:read"))],
)
async def ai_compliance(
    payload: AiComplianceRequest,
    session_id: str = Depends(validated_session_id),
) -> AiComplianceResponse:
    _ensure_processed(session_id)
    content = payload.robots_content
    fetched_url: str | None = None
    if content is None:
        if not payload.robots_url:
            raise HTTPException(
                status_code=422,
                detail="provide robots_url or robots_content",
            )
        try:
            async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as ac:
                r = await ac.get(payload.robots_url)
                r.raise_for_status()
                content = r.text
                fetched_url = str(r.url)
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=422,
                detail=f"failed to fetch robots_url: {exc}",
            ) from exc
    rows_raw = aggregator_ai.ai_compliance(
        session_id,
        robots_content=content or "",
        sample_size=payload.sample_size,
    )
    return AiComplianceResponse(
        robots_url=fetched_url or payload.robots_url,
        rows=[AiComplianceRow(**r) for r in rows_raw],
    )


# ---------------------------------------------------------------------------
# T-B-42 — spoof radar
# ---------------------------------------------------------------------------


@router.get(
    "/{session_id}/ai-bots/spoof-radar",
    response_model=SpoofRadarResponse,
    summary=(
        "T-B-42 — top suspects par score : (IP, AI family) avec UA hors range "
        "officiel / UA polymorphe / FCrDNS failed."
    ),
)
async def spoof_radar(
    top: int = Query(default=50, ge=1, le=500),
    session_id: str = Depends(validated_session_id),
) -> SpoofRadarResponse:
    _ensure_processed(session_id)
    signals = spoof_detector.detect_spoofs(session_id, top=top)
    rows = spoof_detector.to_dict(signals)
    total = sum(s["hits"] for s in rows)
    return SpoofRadarResponse(
        suspects=[SpoofSuspect(**r) for r in rows],
        total_suspect_hits=total,
    )


# ---------------------------------------------------------------------------
# EXT-5 — score GEO/AEO
# ---------------------------------------------------------------------------


@router.get(
    "/{session_id}/geo-score",
    response_model=GeoScoreResponse,
    summary="EXT-5 — score GEO/AEO 0-100 (visibilité IA / Googlebot baseline).",
)
async def geo_score(
    top_urls: int = Query(default=10, ge=1, le=100),
    session_id: str = Depends(validated_session_id),
) -> GeoScoreResponse:
    _ensure_processed(session_id)
    raw = aggregator_ai.geo_score(session_id, top_urls=top_urls)
    return GeoScoreResponse(
        score=raw["score"],
        breakdown=raw["breakdown"],
        googlebot_baseline=raw["googlebot_baseline"],
        top_urls_geo=[GeoTopUrl(**u) for u in raw["top_urls_geo"]],
    )


# Placeholders for compliance / spoof-radar — body filled in T-B-40 / T-B-42
# but exported here so main.py registers a stable router prefix.


__all__ = [
    "AiComplianceResponse",
    "SpoofRadarResponse",
    "SpoofSuspect",
    "router",
]
