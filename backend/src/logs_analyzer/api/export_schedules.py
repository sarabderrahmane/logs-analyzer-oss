"""CRUD ``export_schedules`` — exports analytics planifiés via cron.

Parallèle à ``api/schedules.py`` (qui pilote l'ingest récurrent), mais ici
on planifie un export ressources analytics (top-urls, by-template, …).

Le tick est handled par ``tasks/export_scheduler_task.tick_export_schedules``
sur celery beat (5 min). L'utilisateur peut lister/créer/éditer/supprimer
ses schedules via cette API. Le ``cron`` est validé côté Pydantic.
"""

from __future__ import annotations

from typing import Any, Literal

from croniter import croniter
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator

from logs_analyzer import audit, metadata
from logs_analyzer.api._dependencies import validated_session_id
from logs_analyzer.api._openapi import responses_404_422
from logs_analyzer.api._rbac import require_role
from logs_analyzer.services import export_scheduler

router = APIRouter(
    prefix="/sessions",
    tags=["sessions"],
    responses=responses_404_422,
)


ExportResource = Literal["top-urls", "by-template", "orphans", "stale", "sample-hits"]
ExportFormat = Literal["csv", "xlsx", "json", "parquet"]


class ExportScheduleCreate(BaseModel):
    cron: str = Field(..., min_length=9, max_length=120)
    resource: ExportResource
    fmt: ExportFormat = "csv"
    params: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True

    @field_validator("cron")
    @classmethod
    def _check_cron(cls, v: str) -> str:
        if not croniter.is_valid(v):
            raise ValueError(f"invalid cron expression: {v!r}")
        return v


class ExportSchedulePatch(BaseModel):
    cron: str | None = Field(default=None, min_length=9, max_length=120)
    params: dict[str, Any] | None = None
    enabled: bool | None = None

    @field_validator("cron")
    @classmethod
    def _check_cron(cls, v: str | None) -> str | None:
        if v is not None and not croniter.is_valid(v):
            raise ValueError(f"invalid cron expression: {v!r}")
        return v


class ExportScheduleRead(BaseModel):
    id: str
    session_id: str
    cron: str
    resource: ExportResource
    fmt: ExportFormat
    params: dict[str, Any]
    enabled: bool
    last_run_at: str | None = None
    last_job_id: str | None = None
    next_run_at: str | None = None
    created_at: str
    updated_at: str


def _to_read(s: export_scheduler.ExportSchedule) -> ExportScheduleRead:
    return ExportScheduleRead(
        id=s.id,
        session_id=s.session_id,
        cron=s.cron,
        resource=s.resource,
        fmt=s.fmt,
        params=s.params,
        enabled=s.enabled,
        last_run_at=s.last_run_at,
        last_job_id=s.last_job_id,
        next_run_at=s.next_run_at,
        created_at=s.created_at,
        updated_at=s.updated_at,
    )


def _ensure_session(session_id: str) -> None:
    if metadata.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")


def _ensure_processed(session_id: str) -> None:
    """Refuse la création/modif d'un schedule sur une session pas encore
    ingérée. Sans ça, le tick génèrerait des exports vides ou planterait
    sur une DuckDB absente.
    """
    sess = metadata.get_session(session_id)
    if sess is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")
    if sess.status != "processed":
        raise HTTPException(
            status_code=409,
            detail=(
                f"session status = '{sess.status}' (upload + ingest requis avant "
                "de planifier un export)"
            ),
        )


@router.get(
    "/{session_id}/export-schedules",
    response_model=list[ExportScheduleRead],
    summary="Liste les exports planifiés de la session.",
)
def list_session_export_schedules(
    session_id: str = Depends(validated_session_id),
) -> list[ExportScheduleRead]:
    _ensure_session(session_id)
    return [_to_read(s) for s in export_scheduler.list_schedules(session_id=session_id)]


@router.post(
    "/{session_id}/export-schedules",
    response_model=ExportScheduleRead,
    status_code=status.HTTP_201_CREATED,
    summary="Cree un export planifie (cron).",
    dependencies=[Depends(require_role("editor", "admin"))],
)
def create_session_export_schedule(
    payload: ExportScheduleCreate,
    session_id: str = Depends(validated_session_id),
) -> ExportScheduleRead:
    _ensure_processed(session_id)
    try:
        sched = export_scheduler.create_schedule(
            session_id=session_id,
            resource=payload.resource,
            fmt=payload.fmt,
            cron=payload.cron,
            params=payload.params,
            enabled=payload.enabled,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit.record(
        action="export_schedule.create",
        target_type="session",
        target_id=session_id,
        payload={
            "schedule_id": sched.id,
            "cron": payload.cron,
            "resource": payload.resource,
            "fmt": payload.fmt,
        },
    )
    return _to_read(sched)


@router.patch(
    "/{session_id}/export-schedules/{schedule_id}",
    response_model=ExportScheduleRead,
    summary="Met a jour un export planifie.",
    dependencies=[Depends(require_role("editor", "admin"))],
)
def patch_session_export_schedule(
    schedule_id: str,
    payload: ExportSchedulePatch,
    session_id: str = Depends(validated_session_id),
) -> ExportScheduleRead:
    # Cohérence avec POST : refuser la modif tant que la session n'est
    # pas processed. Sinon, on autorise des params sur une DuckDB absente.
    _ensure_processed(session_id)
    sched = export_scheduler.get_schedule(schedule_id)
    if sched is None or sched.session_id != session_id:
        raise HTTPException(status_code=404, detail=f"schedule not found: {schedule_id}")
    try:
        updated = export_scheduler.update_schedule(
            schedule_id,
            cron=payload.cron,
            params=payload.params,
            enabled=payload.enabled,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail=f"schedule not found: {schedule_id}")
    audit.record(
        action="export_schedule.update",
        target_type="session",
        target_id=session_id,
        payload={"schedule_id": schedule_id},
    )
    return _to_read(updated)


@router.delete(
    "/{session_id}/export-schedules/{schedule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Supprime un export planifie.",
    dependencies=[Depends(require_role("editor", "admin"))],
)
def delete_session_export_schedule(
    schedule_id: str,
    session_id: str = Depends(validated_session_id),
) -> None:
    _ensure_session(session_id)
    sched = export_scheduler.get_schedule(schedule_id)
    if sched is None or sched.session_id != session_id:
        raise HTTPException(status_code=404, detail=f"schedule not found: {schedule_id}")
    export_scheduler.delete_schedule(schedule_id)
    audit.record(
        action="export_schedule.delete",
        target_type="session",
        target_id=session_id,
        payload={"schedule_id": schedule_id},
    )
