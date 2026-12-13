"""T-B-38 — CRUD ``session_views`` + liens courts de partage (phase 5.7).

Une *view* sauvegarde un endpoint analytics + ses query params (filtres,
sort, pagination) sous un nom court pour rejouer plus tard.

Un *shared view* (phase 5.7) stocke un QueryState de l'explorateur côté
serveur sous un ID court URL-safe avec expiration — remplace le hash URL
lz-string qui dépassait 2 000 caractères (audit UX).

Forme stockée :

    {
      "id": "uuid",
      "session_id": "uuid",
      "name": "Top blog 30j",
      "endpoint": "/sessions/{id}/top-urls",
      "params": {"section": "blog", "sort": "hits:desc"},
      "created_by": "alice@example.com",
      "created_at": "2026-04-30T...",
      "updated_at": "...",
    }

Pas d'exécution automatique : le client (frontend) reconstruit l'URL
en injectant ``params`` dans ``endpoint``.
"""

from __future__ import annotations

import json
import secrets
import sqlite3
import uuid as uuidlib
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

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


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class SessionViewCreate(BaseModel):
    """POST /sessions/{id}/views body."""

    name: str = Field(..., min_length=1, max_length=120)
    endpoint: str = Field(..., min_length=1, max_length=200)
    params: dict[str, Any] = Field(default_factory=dict)
    created_by: str | None = Field(default=None, max_length=200)


class SessionViewPatch(BaseModel):
    """PATCH /sessions/{id}/views/{view_id} body."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    endpoint: str | None = Field(default=None, min_length=1, max_length=200)
    params: dict[str, Any] | None = None


class SessionViewRead(BaseModel):
    """Une view stockée."""

    id: str
    session_id: str
    name: str
    endpoint: str
    params: dict[str, Any]
    created_by: str | None = None
    created_at: str
    updated_at: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def _conn() -> Iterator[sqlite3.Connection]:
    conn = connect_metadata()
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _row_to_view(row: sqlite3.Row) -> SessionViewRead:
    params_raw = row["params_json"] or "{}"
    try:
        params = json.loads(params_raw)
    except json.JSONDecodeError:
        params = {}
    return SessionViewRead(
        id=row["id"],
        session_id=row["session_id"],
        name=row["name"],
        endpoint=row["endpoint"],
        params=params,
        created_by=row["created_by"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _ensure_session(session_id: str) -> None:
    if metadata.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.post(
    "/{session_id}/views",
    response_model=SessionViewRead,
    status_code=status.HTTP_201_CREATED,
    summary="T-B-38 — cree une view (filtres + sort + nom)",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def create_view(
    payload: SessionViewCreate,
    session_id: str = Depends(validated_session_id),
) -> SessionViewRead:
    _ensure_session(session_id)
    vid = str(uuidlib.uuid4())
    now = _now()
    with _conn() as c:
        c.execute(
            """
            INSERT INTO session_views
                (id, session_id, name, endpoint, params_json,
                 created_by, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                vid,
                session_id,
                payload.name,
                payload.endpoint,
                json.dumps(payload.params),
                payload.created_by,
                now,
                now,
            ),
        )
        row = c.execute("SELECT * FROM session_views WHERE id = ?", (vid,)).fetchone()
    audit.record(
        action="view.create",
        target_type="session_view",
        target_id=vid,
        payload={"session_id": session_id, "name": payload.name},
    )
    assert row is not None
    return _row_to_view(row)


@router.get(
    "/{session_id}/views",
    response_model=list[SessionViewRead],
    summary="T-B-38 — liste les views d'une session",
)
async def list_views(
    session_id: str = Depends(validated_session_id),
) -> list[SessionViewRead]:
    _ensure_session(session_id)
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM session_views WHERE session_id = ? ORDER BY created_at DESC",
            (session_id,),
        ).fetchall()
    return [_row_to_view(r) for r in rows]


@router.get(
    "/{session_id}/views/{view_id}",
    response_model=SessionViewRead,
    summary="T-B-38 — detail d'une view",
)
async def get_view(
    view_id: str,
    session_id: str = Depends(validated_session_id),
) -> SessionViewRead:
    _ensure_session(session_id)
    with _conn() as c:
        row = c.execute(
            "SELECT * FROM session_views WHERE id = ? AND session_id = ?",
            (view_id, session_id),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"view not found: {view_id}")
    return _row_to_view(row)


@router.patch(
    "/{session_id}/views/{view_id}",
    response_model=SessionViewRead,
    summary="T-B-38 — modifie partiellement une view",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def patch_view(
    payload: SessionViewPatch,
    view_id: str,
    session_id: str = Depends(validated_session_id),
) -> SessionViewRead:
    _ensure_session(session_id)
    updates: dict[str, Any] = {}
    if payload.name is not None:
        updates["name"] = payload.name
    if payload.endpoint is not None:
        updates["endpoint"] = payload.endpoint
    if payload.params is not None:
        updates["params_json"] = json.dumps(payload.params)
    with _conn() as c:
        existing = c.execute(
            "SELECT id FROM session_views WHERE id = ? AND session_id = ?",
            (view_id, session_id),
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"view not found: {view_id}")
        if updates:
            updates["updated_at"] = _now()
            cols = ", ".join(f"{k} = ?" for k in updates)
            c.execute(
                f"UPDATE session_views SET {cols} WHERE id = ?",  # noqa: S608
                (*updates.values(), view_id),
            )
        row = c.execute("SELECT * FROM session_views WHERE id = ?", (view_id,)).fetchone()
    audit.record(
        action="view.patch",
        target_type="session_view",
        target_id=view_id,
        payload=updates,
    )
    assert row is not None
    return _row_to_view(row)


@router.delete(
    "/{session_id}/views/{view_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="T-B-38 — supprime une view",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def delete_view(
    view_id: str,
    session_id: str = Depends(validated_session_id),
) -> None:
    _ensure_session(session_id)
    with _conn() as c:
        cur = c.execute(
            "DELETE FROM session_views WHERE id = ? AND session_id = ?",
            (view_id, session_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail=f"view not found: {view_id}")
    audit.record(
        action="view.delete",
        target_type="session_view",
        target_id=view_id,
        payload={"session_id": session_id},
    )


# ---------------------------------------------------------------------------
# Phase 5.7 — liens courts de partage (shared views)
# ---------------------------------------------------------------------------

# Un QueryState raisonnable pèse < 5 KB ; 20 KB laisse de la marge tout en
# bloquant un abus de stockage via l'endpoint.
_SHARED_STATE_MAX_BYTES = 20_000
_SHARED_DEFAULT_TTL_DAYS = 90
_SHARED_MAX_TTL_DAYS = 365


class SharedViewCreate(BaseModel):
    """POST /sessions/{id}/shared-views body."""

    state: dict[str, Any] = Field(..., description="QueryState de l'explorateur.")
    ttl_days: int | None = Field(
        default=_SHARED_DEFAULT_TTL_DAYS,
        ge=1,
        le=_SHARED_MAX_TTL_DAYS,
        description="Expiration en jours (défaut 90). null = sans expiration.",
    )


class SharedViewRead(BaseModel):
    """Un lien de partage résolu."""

    id: str
    session_id: str
    state: dict[str, Any]
    created_by: str
    created_at: str
    expires_at: str | None = None


def _purge_expired_shared_views(c: sqlite3.Connection) -> None:
    """Purge opportuniste — appelée à chaque création (pas de cron dédié)."""
    c.execute(
        "DELETE FROM shared_views WHERE expires_at IS NOT NULL AND expires_at < ?",
        (_now(),),
    )


@router.post(
    "/{session_id}/shared-views",
    response_model=SharedViewRead,
    status_code=status.HTTP_201_CREATED,
    summary="Phase 5.7 — crée un lien court de partage pour un QueryState.",
    dependencies=[Depends(require_role("viewer", "editor", "admin"))],
)
async def create_shared_view(
    payload: SharedViewCreate,
    session_id: str = Depends(validated_session_id),
) -> SharedViewRead:
    _ensure_session(session_id)
    state_json = json.dumps(payload.state, separators=(",", ":"))
    if len(state_json.encode("utf-8")) > _SHARED_STATE_MAX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"state too large (> {_SHARED_STATE_MAX_BYTES} bytes)",
        )
    share_id = secrets.token_urlsafe(8)  # 11 chars URL-safe, non devinable
    now = _now()
    expires_at = (
        (datetime.now(UTC) + timedelta(days=payload.ttl_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        if payload.ttl_days is not None
        else None
    )
    creator = audit.current_actor.get()
    with _conn() as c:
        _purge_expired_shared_views(c)
        c.execute(
            """
            INSERT INTO shared_views
                (id, session_id, state_json, created_by, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (share_id, session_id, state_json, creator, now, expires_at),
        )
    audit.record(
        action="shared_view.create",
        target_type="shared_view",
        target_id=share_id,
        payload={"session_id": session_id, "expires_at": expires_at},
    )
    return SharedViewRead(
        id=share_id,
        session_id=session_id,
        state=payload.state,
        created_by=creator,
        created_at=now,
        expires_at=expires_at,
    )


@router.get(
    "/{session_id}/shared-views/{share_id}",
    response_model=SharedViewRead,
    summary="Phase 5.7 — résout un lien court de partage.",
)
async def get_shared_view(
    share_id: str,
    session_id: str = Depends(validated_session_id),
) -> SharedViewRead:
    _ensure_session(session_id)
    with _conn() as c:
        row = c.execute(
            "SELECT * FROM shared_views WHERE id = ? AND session_id = ?",
            (share_id, session_id),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"shared view not found: {share_id}")
    if row["expires_at"] is not None and row["expires_at"] < _now():
        raise HTTPException(status_code=410, detail=f"shared view expired: {share_id}")
    try:
        state = json.loads(row["state_json"])
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail="corrupted shared view state") from exc
    return SharedViewRead(
        id=row["id"],
        session_id=row["session_id"],
        state=state,
        created_by=row["created_by"],
        created_at=row["created_at"],
        expires_at=row["expires_at"],
    )
