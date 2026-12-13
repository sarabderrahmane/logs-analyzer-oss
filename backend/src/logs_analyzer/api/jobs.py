"""T-B-10 — Router /api/jobs : suivi des tasks Celery.

- ``GET /api/jobs/{job_id}`` : snapshot du job.
- ``GET /api/jobs/{job_id}/stream`` : SSE qui re-pousse l'état toutes les
  500ms jusqu'à ``state in {done, failed}``. Frontend l'utilise pour
  afficher la progress bar sans poller en boucle.
- ``GET /api/jobs`` : liste des N derniers jobs.

Path validation : ``job_id`` doit être un UUID v4.

T-B-16 : tous les endpoints typés via `response_model`.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status
from sse_starlette.sse import EventSourceResponse

from logs_analyzer import jobs as jobs_mod
from logs_analyzer import metadata
from logs_analyzer.api._dependencies import principal_has_scope
from logs_analyzer.api._openapi import responses_404_422
from logs_analyzer.api._pagination import (
    PaginationParams,
    SortQueryParam,
    pagination,
    parse_sort,
)
from logs_analyzer.middleware.auth import request_principal
from logs_analyzer.schemas import IngestJobRead, Page

router = APIRouter(
    prefix="/jobs",
    tags=["jobs"],
    responses=responses_404_422,
)


def validated_job_id(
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
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="job_id must be a valid UUID",
        ) from exc


_JOBS_SORT_WHITELIST = {"created_at", "updated_at", "state"}


@router.get(
    "",
    response_model=Page[IngestJobRead],
    summary="Liste les jobs (paginées, tri par défaut created_at:desc)",
)
async def list_jobs(
    request: Request,
    page_params: PaginationParams = Depends(pagination),
    sort: SortQueryParam = None,
) -> Page[IngestJobRead]:
    parse_sort(
        sort,
        whitelist=_JOBS_SORT_WHITELIST,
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
    source = (
        jobs_mod.list_recent_jobs_for_project(
            project_id,
            limit=page_params.limit,
            offset=page_params.offset,
        )
        if project_id is not None
        else jobs_mod.list_recent_jobs(
            limit=page_params.limit,
            offset=page_params.offset,
        )
    )
    items = [IngestJobRead(**jobs_mod.job_to_dict(j)) for j in source]
    total = (
        jobs_mod.count_jobs_for_project(project_id)
        if project_id is not None
        else jobs_mod.count_jobs()
    )
    return Page[IngestJobRead].build(
        items=items,
        total=total,
        page=page_params.page,
        per_page=page_params.per_page,
    )


@router.get(
    "/{job_id}",
    response_model=IngestJobRead,
    summary="Snapshot d'un job",
)
async def get_job(
    request: Request,
    job_id: str = Depends(validated_job_id),
) -> IngestJobRead:
    j = jobs_mod.get_job(job_id)
    if j is None:
        raise HTTPException(status_code=404, detail=f"job not found: {job_id}")
    _ensure_job_access(request, j)
    return IngestJobRead(**jobs_mod.job_to_dict(j))


@router.get("/{job_id}/stream", summary="SSE — état du job en temps réel")
async def stream_job(
    request: Request,
    job_id: str = Depends(validated_job_id),
) -> EventSourceResponse:
    """Re-pousse l'état toutes les 500ms tant que le job tourne.

    Le client ferme automatiquement la connexion à la dernière event
    (où ``state in {done, failed}``).
    """
    initial = jobs_mod.get_job(job_id)
    if initial is None:
        raise HTTPException(status_code=404, detail=f"job not found: {job_id}")
    _ensure_job_access(request, initial)

    async def _events() -> AsyncIterator[dict[str, Any]]:
        last_serialized: str | None = None
        terminal_states = {"done", "failed"}
        # Limite de sécurité : 30 min max par stream
        max_iterations = 30 * 60 * 2  # 500ms * max_iterations = 30 min
        for _ in range(max_iterations):
            job = jobs_mod.get_job(job_id)
            if job is None:
                yield {"event": "error", "data": "job vanished"}
                return
            d = jobs_mod.job_to_dict(job)
            import json

            payload = json.dumps(d, default=str)
            if payload != last_serialized:
                yield {"event": "update", "data": payload}
                last_serialized = payload
            if job.state in terminal_states:
                return
            await asyncio.sleep(0.5)

    return EventSourceResponse(_events())


def _ensure_job_access(request: Request, job: jobs_mod.Job) -> None:
    principal = request_principal(request)
    if principal is None or principal.get("kind") == "static_api_key":
        return
    if not principal_has_scope(principal, "session:read"):
        raise HTTPException(status_code=403, detail="missing scope: session:read")
    if principal.get("kind") == "jwt":
        # Bug attrapé par le smoke prod (audit P0.1) : les principals JWT
        # sont cross-tenant par design (project_id=None tant que les
        # memberships n'existent pas — audit P1.5). L'ancien code exigeait
        # un project_id → TOUT user UI recevait 404 sur ses propres jobs
        # dès que l'auth était activée. Le scope session:read (mappé du
        # rôle) suffit ici, comme sur les routes sessions.
        return
    # Clés API projet : scoping strict — un job d'un autre projet est
    # invisible (404 anti-énumération, pas 403).
    if job.session_id is None:
        raise HTTPException(status_code=404, detail=f"job not found: {job.id}")
    session = metadata.get_session(job.session_id)
    project_id = principal.get("project_id")
    if session is None or not project_id or session.project_id != project_id:
        raise HTTPException(status_code=404, detail=f"job not found: {job.id}")
