"""T-B-44 — CRUD annotations."""

from __future__ import annotations

import sqlite3
import uuid as uuidlib
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from logs_analyzer import audit, metadata
from logs_analyzer.api._dependencies import validated_session_id
from logs_analyzer.api._openapi import responses_404_422
from logs_analyzer.api._rbac import require_role
from logs_analyzer.schemas.annotations import (
    AnnotationCreate,
    AnnotationPatch,
    AnnotationRead,
)
from logs_analyzer.sqlite_util import connect_metadata

router = APIRouter(
    prefix="/sessions",
    tags=["annotations"],
    responses=responses_404_422,
)


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def _conn() -> Any:
    c = connect_metadata()
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def _ensure_session(session_id: str) -> None:
    if metadata.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")


def _row_to_read(row: sqlite3.Row) -> AnnotationRead:
    return AnnotationRead(
        id=row["id"],
        session_id=row["session_id"],
        kind=row["kind"],
        ts=row["ts"],
        label=row["label"],
        description=row["description"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@router.post(
    "/{session_id}/annotations",
    response_model=AnnotationRead,
    status_code=status.HTTP_201_CREATED,
    summary="T-B-44 — cree une annotation (release|migration|incident|note).",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def create_annotation(
    payload: AnnotationCreate,
    session_id: str = Depends(validated_session_id),
) -> AnnotationRead:
    _ensure_session(session_id)
    aid = str(uuidlib.uuid4())
    now = _now()
    with _conn() as c:
        c.execute(
            """
            INSERT INTO session_annotations
                (id, session_id, kind, ts, label, description, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                aid,
                session_id,
                payload.kind,
                payload.ts,
                payload.label,
                payload.description,
                now,
                now,
            ),
        )
        row = c.execute("SELECT * FROM session_annotations WHERE id = ?", (aid,)).fetchone()
    audit.record(
        action="annotation.create",
        target_type="annotation",
        target_id=aid,
        payload={"session_id": session_id, "kind": payload.kind, "label": payload.label},
    )
    assert row is not None
    return _row_to_read(row)


@router.get(
    "/{session_id}/annotations",
    response_model=list[AnnotationRead],
    summary="T-B-44 — liste les annotations d'une session, triees ts asc.",
)
async def list_annotations(
    session_id: str = Depends(validated_session_id),
) -> list[AnnotationRead]:
    _ensure_session(session_id)
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM session_annotations WHERE session_id = ? ORDER BY ts ASC",
            (session_id,),
        ).fetchall()
    return [_row_to_read(r) for r in rows]


@router.patch(
    "/{session_id}/annotations/{annotation_id}",
    response_model=AnnotationRead,
    summary="T-B-44 — modifie partiellement une annotation.",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def patch_annotation(
    payload: AnnotationPatch,
    annotation_id: str,
    session_id: str = Depends(validated_session_id),
) -> AnnotationRead:
    _ensure_session(session_id)
    updates = payload.model_dump(exclude_unset=True)
    with _conn() as c:
        existing = c.execute(
            "SELECT id FROM session_annotations WHERE id = ? AND session_id = ?",
            (annotation_id, session_id),
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"annotation not found: {annotation_id}")
        if updates:
            updates["updated_at"] = _now()
            cols = ", ".join(f"{k} = ?" for k in updates)
            c.execute(
                f"UPDATE session_annotations SET {cols} WHERE id = ?",  # noqa: S608
                (*updates.values(), annotation_id),
            )
        row = c.execute(
            "SELECT * FROM session_annotations WHERE id = ?", (annotation_id,)
        ).fetchone()
    audit.record(
        action="annotation.patch",
        target_type="annotation",
        target_id=annotation_id,
        payload=updates,
    )
    assert row is not None
    return _row_to_read(row)


@router.delete(
    "/{session_id}/annotations/{annotation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="T-B-44 — supprime une annotation.",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def delete_annotation(
    annotation_id: str,
    session_id: str = Depends(validated_session_id),
) -> None:
    _ensure_session(session_id)
    with _conn() as c:
        cur = c.execute(
            "DELETE FROM session_annotations WHERE id = ? AND session_id = ?",
            (annotation_id, session_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail=f"annotation not found: {annotation_id}")
    audit.record(
        action="annotation.delete",
        target_type="annotation",
        target_id=annotation_id,
        payload={"session_id": session_id},
    )


def list_annotations_for_session(session_id: str) -> list[dict[str, Any]]:
    """Helper exposé pour autres modules (timeline overlay)."""
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM session_annotations WHERE session_id = ? ORDER BY ts ASC",
            (session_id,),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "session_id": r["session_id"],
            "kind": r["kind"],
            "ts": r["ts"],
            "label": r["label"],
            "description": r["description"],
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
        }
        for r in rows
    ]
