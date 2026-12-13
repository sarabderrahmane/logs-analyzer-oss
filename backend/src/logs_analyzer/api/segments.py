"""Phase 6.1 étape 1 — segments nommés centralisés (audit, écart Oncrawl).

Un segment est un dict de filtres backend nommé et persisté, applicable
à plusieurs analyses. Trois portées :

- ``session`` : visible uniquement sur la session ;
- ``project`` : visible sur toutes les sessions du projet — c'est le
  cœur de l'écart avec Oncrawl/Botify (définir « Pages produit » une
  fois, l'appliquer partout) ;
- ``global``  : visible sur toutes les sessions.

``GET /sessions/{id}/segments`` fusionne les trois portées pour le
picker. Chaque modification incrémente ``version`` et snapshotte l'état
précédent dans ``segment_revisions`` (rollback/traçabilité).

Les ``params`` sont validés contre la whitelist des filtres analytics
(mêmes clés que lib/segments.ts côté frontend) ; les regex passent par
le garde ReDoS de api/_filters.
"""

from __future__ import annotations

import json
import secrets
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any, Literal

import structlog
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from logs_analyzer import audit, metadata
from logs_analyzer.api._dependencies import validated_session_id
from logs_analyzer.api._filters import parse_metric_filter, validate_regex_filter
from logs_analyzer.api._openapi import responses_404_422
from logs_analyzer.api._rbac import require_role
from logs_analyzer.db.dialect import upsert_sql
from logs_analyzer.sqlite_util import connect_metadata, metadata_dialect

log = structlog.get_logger()

router = APIRouter(tags=["segments"], responses=responses_404_422)

# Mêmes clés que SEGMENT_QUERY_KEYS côté frontend (lib/segments.ts),
# hors sort/pagination qui ne décrivent pas un périmètre de données.
ALLOWED_PARAM_KEYS = {
    "bot_family",
    "status_min",
    "status_max",
    "section",
    "url_glob",
    "url_regex",
    "template",
    "template_glob",
    "template_regex",
    "indexable",
    "host",
    # Phase 6.2 étape 2 — filtre sur une métrique externe (url_metrics).
    "metric_filter",
}
_MAX_VALUE_LEN = 500


def _validate_params(params: dict[str, Any]) -> dict[str, str]:
    if not params:
        raise HTTPException(status_code=422, detail="params must not be empty")
    unknown = set(params) - ALLOWED_PARAM_KEYS
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"unknown segment params: {', '.join(sorted(unknown))}",
        )
    cleaned: dict[str, str] = {}
    for key, value in params.items():
        if value is None or value == "":
            continue
        text = str(value)
        if len(text) > _MAX_VALUE_LEN:
            raise HTTPException(
                status_code=422,
                detail=f"param {key} too long (>{_MAX_VALUE_LEN} chars)",
            )
        if key in ("url_regex", "template_regex"):
            validate_regex_filter(text)
        if key == "metric_filter":
            parse_metric_filter(text)
        cleaned[key] = text
    if not cleaned:
        raise HTTPException(status_code=422, detail="params must not be empty")
    return cleaned


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class SegmentCreate(BaseModel):
    """POST /sessions/{id}/segments body."""

    name: str = Field(..., min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    scope: Literal["session", "project", "global"] = "session"
    params: dict[str, Any]

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name must not be blank")
        return v


class SegmentPatch(BaseModel):
    """PATCH /segments/{id} body."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    params: dict[str, Any] | None = None


class SegmentRead(BaseModel):
    """Un segment nommé."""

    id: str
    name: str
    description: str | None = None
    scope: str
    session_id: str | None = None
    project_id: str | None = None
    params: dict[str, str]
    version: int
    created_by: str | None = None
    created_at: str
    updated_at: str


class SegmentRevisionRead(BaseModel):
    """Une révision antérieure d'un segment."""

    version: int
    name: str
    params: dict[str, str]
    updated_by: str | None = None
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


def _row_to_segment(row: sqlite3.Row) -> SegmentRead:
    try:
        params = json.loads(row["params_json"] or "{}")
    except json.JSONDecodeError:
        params = {}
    return SegmentRead(
        id=row["id"],
        name=row["name"],
        description=row["description"],
        scope=row["scope"],
        session_id=row["session_id"],
        project_id=row["project_id"],
        params=params,
        version=row["version"],
        created_by=row["created_by"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _get_segment(conn: sqlite3.Connection, segment_id: str) -> sqlite3.Row:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM segments WHERE id = ?", (segment_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"segment not found: {segment_id}")
    return row


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get(
    "/sessions/{session_id}/segments",
    response_model=list[SegmentRead],
    summary=(
        "Phase 6.1 — segments applicables à la session : portée session "
        "∪ projet de la session ∪ globale, du plus spécifique au plus large."
    ),
)
async def list_segments_for_session(
    session_id: str = Depends(validated_session_id),
) -> list[SegmentRead]:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")
    with _conn() as conn:
        rows = conn.execute(
            """
            SELECT * FROM segments
            WHERE (scope = 'session' AND session_id = ?)
               OR (scope = 'project' AND project_id IS NOT NULL AND project_id = ?)
               OR scope = 'global'
            ORDER BY CASE scope
                       WHEN 'session' THEN 0
                       WHEN 'project' THEN 1
                       ELSE 2
                     END, name COLLATE NOCASE
            """,
            (session_id, s.project_id),
        ).fetchall()
    return [_row_to_segment(row) for row in rows]


@router.post(
    "/sessions/{session_id}/segments",
    response_model=SegmentRead,
    status_code=201,
    dependencies=[Depends(require_role("editor", "admin"))],
    summary="Phase 6.1 — crée un segment nommé (portée session/projet/globale).",
)
async def create_segment(
    body: SegmentCreate,
    session_id: str = Depends(validated_session_id),
) -> SegmentRead:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")
    if body.scope == "project" and not s.project_id:
        raise HTTPException(
            status_code=422,
            detail="session has no project: cannot create a project-scoped segment",
        )
    params = _validate_params(body.params)

    segment_id = secrets.token_urlsafe(8)
    now = _now()
    with _conn() as conn:
        conn.execute(
            """
            INSERT INTO segments
                (id, name, description, scope, session_id, project_id,
                 params_json, version, created_by, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
            """,
            (
                segment_id,
                body.name,
                body.description,
                body.scope,
                session_id if body.scope == "session" else None,
                s.project_id if body.scope == "project" else None,
                json.dumps(params),
                audit.current_actor.get(),
                now,
                now,
            ),
        )
        row = _get_segment(conn, segment_id)
    audit.record(
        action="segment.create",
        target_type="segment",
        target_id=segment_id,
        payload={"name": body.name, "scope": body.scope, "session_id": session_id},
    )
    return _row_to_segment(row)


@router.patch(
    "/segments/{segment_id}",
    response_model=SegmentRead,
    dependencies=[Depends(require_role("editor", "admin"))],
    summary=(
        "Phase 6.1 — modifie un segment : version incrémentée, état "
        "précédent snapshotté dans segment_revisions."
    ),
)
async def patch_segment(segment_id: str, body: SegmentPatch) -> SegmentRead:
    if body.name is None and body.description is None and body.params is None:
        raise HTTPException(status_code=422, detail="nothing to update")
    params = _validate_params(body.params) if body.params is not None else None

    now = _now()
    with _conn() as conn:
        row = _get_segment(conn, segment_id)
        # Snapshot AVANT modification : la révision N décrit l'état de la
        # version N, la ligne courante devient N+1. Upsert dialect-aware
        # (phase 4.4) : clé (segment_id, version).
        conn.execute(
            upsert_sql(
                "segment_revisions",
                ["segment_id", "version", "name", "params_json", "updated_by", "updated_at"],
                conflict=["segment_id", "version"],
                update=["name", "params_json", "updated_by", "updated_at"],
                dialect=metadata_dialect(),
            ),
            (
                segment_id,
                row["version"],
                row["name"],
                row["params_json"],
                row["created_by"],
                row["updated_at"],
            ),
        )
        conn.execute(
            """
            UPDATE segments
            SET name = COALESCE(?, name),
                description = COALESCE(?, description),
                params_json = COALESCE(?, params_json),
                version = version + 1,
                updated_at = ?
            WHERE id = ?
            """,
            (
                body.name,
                body.description,
                json.dumps(params) if params is not None else None,
                now,
                segment_id,
            ),
        )
        row = _get_segment(conn, segment_id)
    audit.record(
        action="segment.update",
        target_type="segment",
        target_id=segment_id,
        payload={"version": row["version"]},
    )
    return _row_to_segment(row)


@router.delete(
    "/segments/{segment_id}",
    status_code=204,
    dependencies=[Depends(require_role("editor", "admin"))],
    summary="Phase 6.1 — supprime un segment (les révisions sont purgées).",
)
async def delete_segment(segment_id: str) -> None:
    with _conn() as conn:
        row = _get_segment(conn, segment_id)
        conn.execute("DELETE FROM segments WHERE id = ?", (segment_id,))
        conn.execute("DELETE FROM segment_revisions WHERE segment_id = ?", (segment_id,))
    audit.record(
        action="segment.delete",
        target_type="segment",
        target_id=segment_id,
        payload={"name": row["name"], "scope": row["scope"]},
    )


@router.get(
    "/segments/{segment_id}/revisions",
    response_model=list[SegmentRevisionRead],
    summary="Phase 6.1 — historique des révisions d'un segment (récent d'abord).",
)
async def list_segment_revisions(segment_id: str) -> list[SegmentRevisionRead]:
    with _conn() as conn:
        _get_segment(conn, segment_id)
        rows = conn.execute(
            "SELECT * FROM segment_revisions WHERE segment_id = ? ORDER BY version DESC",
            (segment_id,),
        ).fetchall()
    out: list[SegmentRevisionRead] = []
    for row in rows:
        try:
            params = json.loads(row["params_json"] or "{}")
        except json.JSONDecodeError:
            params = {}
        out.append(
            SegmentRevisionRead(
                version=row["version"],
                name=row["name"],
                params=params,
                updated_by=row["updated_by"],
                updated_at=row["updated_at"],
            )
        )
    return out
