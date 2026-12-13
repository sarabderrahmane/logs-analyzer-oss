"""Router /sessions/{id}/log-manager — Phase D.

Endpoints :
- ``GET    /``           — fichiers ingérés (KPIs + agrégats).
- ``GET    /errors``     — échantillon de lignes rejetées.
- ``POST   /reprocess``  — re-ingère un fichier déjà importé (si encore présent).
"""

from __future__ import annotations

from pathlib import Path

import anyio.to_thread
import structlog
from fastapi import APIRouter, Depends, HTTPException, Query

from logs_analyzer import audit, jobs, metadata
from logs_analyzer.api._dependencies import validated_session_id
from logs_analyzer.api._openapi import responses_404_409_422
from logs_analyzer.api._rbac import require_role
from logs_analyzer.schemas.log_manager import (
    IngestFileRow,
    IngestFilesResponse,
    ParseErrorRow,
    ReprocessResult,
)
from logs_analyzer.services.log_manager import (
    list_ingest_files,
    list_parse_errors,
)
from logs_analyzer.tasks.ingest_task import ingest_task

log = structlog.get_logger()


router = APIRouter(
    prefix="/sessions/{session_id}/log-manager",
    tags=["log-manager"],
    responses=responses_404_409_422,
)


@router.get(
    "",
    response_model=IngestFilesResponse,
    summary="Liste les fichiers ingérés et les KPIs de qualité",
)
async def get_log_manager(
    session_id: str = Depends(validated_session_id),
) -> IngestFilesResponse:
    rows = list_ingest_files(session_id)
    items = [IngestFileRow(**r) for r in rows]
    total_lines = sum(r["total_lines"] or 0 for r in rows)
    parsed = sum(r["parsed_hits"] or 0 for r in rows)
    rejected = sum(r["rejected_lines"] or 0 for r in rows)
    error_rate = round(rejected / total_lines, 4) if total_lines > 0 else 0.0
    return IngestFilesResponse(
        items=items,
        total=len(items),
        aggregate_total_lines=total_lines,
        aggregate_parsed_hits=parsed,
        aggregate_rejected_lines=rejected,
        aggregate_error_rate=error_rate,
    )


@router.get(
    "/errors",
    response_model=list[ParseErrorRow],
    summary="Échantillon des lignes rejetées (cap 200 par fichier)",
)
async def get_parse_errors(
    ingest_file_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    session_id: str = Depends(validated_session_id),
) -> list[ParseErrorRow]:
    rows = list_parse_errors(session_id, ingest_file_id=ingest_file_id, limit=limit)
    return [ParseErrorRow(**r) for r in rows]


@router.post(
    "/reprocess",
    response_model=ReprocessResult,
    summary="Re-déclenche l'ingest d'un fichier déjà ingéré (si toujours présent)",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def reprocess(
    ingest_file_id: str = Query(...),
    mode: str = Query(default="replace", pattern=r"^(replace|append|dedup)$"),
    session_id: str = Depends(validated_session_id),
) -> ReprocessResult:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")

    rows = list_ingest_files(session_id)
    target = next((r for r in rows if r["id"] == ingest_file_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="ingest_file not found")

    file_path_str = target.get("file_path")
    if not file_path_str:
        raise HTTPException(
            status_code=410,
            detail=(
                "Le fichier d'origine n'est plus connu (file_path vide). "
                "Réuploadez le fichier pour le re-traiter."
            ),
        )
    file_path = Path(file_path_str)
    exists = await anyio.to_thread.run_sync(file_path.exists)
    if not exists:
        raise HTTPException(
            status_code=410,
            detail=(
                f"Le fichier d'origine a été supprimé ({file_path.name}). "
                "Le worker l'efface après chaque ingest réussi."
            ),
        )

    job = jobs.create_job(
        session_id=session_id,
        kind="ingest",
        file_name=target["file_name"],
        file_path=str(file_path),
    )
    metadata.update_session(session_id, status="processing")
    ingest_task.delay(job.id, mode=mode)

    audit.record(
        action="log_manager.reprocess",
        target_type="session",
        target_id=session_id,
        payload={
            "ingest_file_id": ingest_file_id,
            "job_id": job.id,
            "mode": mode,
        },
    )
    return ReprocessResult(
        job_id=job.id,
        status="queued",
        file_name=target["file_name"],
    )
