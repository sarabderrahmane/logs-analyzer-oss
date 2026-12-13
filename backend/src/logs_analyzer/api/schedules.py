"""T-B-35 — CRUD ``session_schedules`` + cron validation.

V1 stocke uniquement la définition. Le tick Celery beat
(:func:`tasks.scheduler_task.tick_schedules`) lira ``next_run_at <= now``
et déclenchera un job d'ingestion. Le ``source_kind=manual`` est le seul
supporté en Phase 2 ; ``s3``/``sftp``/``http`` arrivent en T-B-58.
"""

from __future__ import annotations

import json
import sqlite3
import uuid as uuidlib
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any, Literal

from croniter import croniter
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator

from logs_analyzer import audit, metadata
from logs_analyzer.api._dependencies import validated_session_id
from logs_analyzer.api._openapi import responses_404_422
from logs_analyzer.api._rbac import require_role
from logs_analyzer.sqlite_util import connect_metadata

router = APIRouter(
    prefix="/sessions",
    tags=["sessions"],
    responses=responses_404_422,
)


SourceKind = Literal["manual", "s3", "sftp", "http"]


class ScheduleCreate(BaseModel):
    cron: str = Field(..., min_length=9, max_length=120)
    source_kind: SourceKind = "manual"
    source_config: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True

    @field_validator("cron")
    @classmethod
    def _check_cron(cls, v: str) -> str:
        if not croniter.is_valid(v):
            raise ValueError(f"invalid cron expression: {v!r}")
        return v


class SchedulePatch(BaseModel):
    cron: str | None = Field(default=None, min_length=9, max_length=120)
    source_kind: SourceKind | None = None
    source_config: dict[str, Any] | None = None
    enabled: bool | None = None

    @field_validator("cron")
    @classmethod
    def _check_cron(cls, v: str | None) -> str | None:
        if v is not None and not croniter.is_valid(v):
            raise ValueError(f"invalid cron expression: {v!r}")
        return v


class ScheduleRead(BaseModel):
    id: str
    session_id: str
    cron: str
    source_kind: SourceKind
    source_config: dict[str, Any]
    enabled: bool
    last_run_at: str | None = None
    next_run_at: str | None = None
    created_at: str
    updated_at: str


# ---------------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(UTC)


def _now_iso() -> str:
    return _now().strftime("%Y-%m-%dT%H:%M:%SZ")


def _next_run(cron: str, base: datetime | None = None) -> str:
    base = base or _now()
    it = croniter(cron, base)
    nxt: datetime = it.get_next(datetime)
    return nxt.strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def _conn() -> Iterator[sqlite3.Connection]:
    conn = connect_metadata()
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _row_to_schedule(row: sqlite3.Row) -> ScheduleRead:
    cfg_raw = row["source_config_json"] or "{}"
    try:
        cfg = json.loads(cfg_raw)
    except json.JSONDecodeError:
        cfg = {}
    return ScheduleRead(
        id=row["id"],
        session_id=row["session_id"],
        cron=row["cron"],
        source_kind=row["source_kind"],
        source_config=cfg,
        enabled=bool(row["enabled"]),
        last_run_at=row["last_run_at"],
        next_run_at=row["next_run_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _ensure_session(session_id: str) -> None:
    if metadata.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")


# ---------------------------------------------------------------------------


@router.post(
    "/{session_id}/schedules",
    response_model=ScheduleRead,
    status_code=status.HTTP_201_CREATED,
    summary="T-B-35 — cree un schedule (cron + source) pour une session",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def create_schedule(
    payload: ScheduleCreate,
    session_id: str = Depends(validated_session_id),
) -> ScheduleRead:
    _ensure_session(session_id)
    sid_ = str(uuidlib.uuid4())
    now = _now_iso()
    nxt = _next_run(payload.cron)
    with _conn() as c:
        c.execute(
            """
            INSERT INTO session_schedules
                (id, session_id, cron, source_kind, source_config_json,
                 enabled, last_run_at, next_run_at, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?, ?)
            """,
            (
                sid_,
                session_id,
                payload.cron,
                payload.source_kind,
                json.dumps(payload.source_config),
                int(payload.enabled),
                nxt,
                now,
                now,
            ),
        )
        row = c.execute("SELECT * FROM session_schedules WHERE id = ?", (sid_,)).fetchone()
    audit.record(
        action="schedule.create",
        target_type="session_schedule",
        target_id=sid_,
        payload={"session_id": session_id, "cron": payload.cron},
    )
    assert row is not None
    return _row_to_schedule(row)


@router.get(
    "/{session_id}/schedules",
    response_model=list[ScheduleRead],
    summary="T-B-35 — liste les schedules d'une session",
)
async def list_schedules(
    session_id: str = Depends(validated_session_id),
) -> list[ScheduleRead]:
    _ensure_session(session_id)
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM session_schedules WHERE session_id = ? ORDER BY created_at DESC",
            (session_id,),
        ).fetchall()
    return [_row_to_schedule(r) for r in rows]


@router.patch(
    "/{session_id}/schedules/{schedule_id}",
    response_model=ScheduleRead,
    summary="T-B-35 — modifie partiellement un schedule",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def patch_schedule(
    payload: SchedulePatch,
    schedule_id: str,
    session_id: str = Depends(validated_session_id),
) -> ScheduleRead:
    _ensure_session(session_id)
    updates: dict[str, Any] = {}
    if payload.cron is not None:
        updates["cron"] = payload.cron
        updates["next_run_at"] = _next_run(payload.cron)
    if payload.source_kind is not None:
        updates["source_kind"] = payload.source_kind
    if payload.source_config is not None:
        updates["source_config_json"] = json.dumps(payload.source_config)
    if payload.enabled is not None:
        updates["enabled"] = int(payload.enabled)
    with _conn() as c:
        existing = c.execute(
            "SELECT id FROM session_schedules WHERE id = ? AND session_id = ?",
            (schedule_id, session_id),
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"schedule not found: {schedule_id}")
        if updates:
            updates["updated_at"] = _now_iso()
            cols = ", ".join(f"{k} = ?" for k in updates)
            c.execute(
                f"UPDATE session_schedules SET {cols} WHERE id = ?",  # noqa: S608
                (*updates.values(), schedule_id),
            )
        row = c.execute("SELECT * FROM session_schedules WHERE id = ?", (schedule_id,)).fetchone()
    audit.record(
        action="schedule.patch",
        target_type="session_schedule",
        target_id=schedule_id,
        payload=updates,
    )
    assert row is not None
    return _row_to_schedule(row)


@router.delete(
    "/{session_id}/schedules/{schedule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="T-B-35 — supprime un schedule",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def delete_schedule(
    schedule_id: str,
    session_id: str = Depends(validated_session_id),
) -> None:
    _ensure_session(session_id)
    with _conn() as c:
        cur = c.execute(
            "DELETE FROM session_schedules WHERE id = ? AND session_id = ?",
            (schedule_id, session_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail=f"schedule not found: {schedule_id}")
    audit.record(
        action="schedule.delete",
        target_type="session_schedule",
        target_id=schedule_id,
        payload={"session_id": session_id},
    )
