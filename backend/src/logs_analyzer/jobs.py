"""T-B-10 — Modèle Job SQLite + helpers CRUD.

Un Job représente une opération asynchrone exécutée par un worker
Celery. État machine simple :

    queued → running → done
                    ↘ failed

Champs clés :
- ``progress_pct`` (0.0 → 100.0) mis à jour par le worker.
- ``hits_processed`` (compteur incrémental).
- ``error`` (string tronquée 1KB) si state=failed.

Les Jobs vivent dans la même base SQLite metadata que les sessions
(table créée par migration 0003). Les Jobs survivent au restart du
process — le frontend peut polling après reconnexion.
"""

from __future__ import annotations

import sqlite3
import uuid as uuidlib
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from logs_analyzer.migrations import apply_metadata_migrations
from logs_analyzer.sqlite_util import connect_metadata

JobState = Literal["queued", "running", "done", "failed"]
JobKind = Literal["ingest", "export"]


@dataclass
class Job:
    id: str
    session_id: str | None
    kind: str
    state: str  # JobState mais SQLite stocke en str
    progress_pct: float
    hits_processed: int
    error: str | None
    file_name: str | None
    file_path: str | None
    created_at: str
    updated_at: str


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


@contextmanager
def _conn() -> Any:
    conn = connect_metadata()
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _ensure_schema() -> None:
    """Idempotent. Délègue au runner T-B-14 (migration 0003)."""
    with _conn() as c:
        apply_metadata_migrations(c)


def create_job(
    *,
    session_id: str | None,
    kind: str,
    file_name: str | None = None,
    file_path: str | None = None,
) -> Job:
    _ensure_schema()
    jid = str(uuidlib.uuid4())
    now = _now()
    with _conn() as c:
        c.execute(
            """INSERT INTO jobs
               (id, session_id, kind, state, progress_pct, hits_processed,
                error, file_name, file_path, created_at, updated_at)
               VALUES (?, ?, ?, 'queued', 0.0, 0, NULL, ?, ?, ?, ?)""",
            (jid, session_id, kind, file_name, file_path, now, now),
        )
    return Job(
        id=jid,
        session_id=session_id,
        kind=kind,
        state="queued",
        progress_pct=0.0,
        hits_processed=0,
        error=None,
        file_name=file_name,
        file_path=file_path,
        created_at=now,
        updated_at=now,
    )


def get_job(job_id: str) -> Job | None:
    _ensure_schema()
    with _conn() as c:
        row = c.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if not row:
        return None
    return Job(**dict(row))


def update_job(job_id: str, **fields: Any) -> None:
    """Mise à jour partielle. Whitelist des champs autorisés."""
    if not fields:
        return
    allowed = {
        "state",
        "progress_pct",
        "hits_processed",
        "error",
        "file_name",
        "file_path",
    }
    bad = set(fields) - allowed
    if bad:
        raise ValueError(f"Field(s) not updatable: {bad}")
    fields["updated_at"] = _now()
    cols = ", ".join(f"{k} = ?" for k in fields)
    _ensure_schema()
    with _conn() as c:
        sql = f"UPDATE jobs SET {cols} WHERE id = ?"  # noqa: S608 — cols whitelisté
        c.execute(sql, (*fields.values(), job_id))


def list_recent_jobs(*, limit: int = 50, offset: int = 0) -> list[Job]:
    _ensure_schema()
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    return [Job(**dict(r)) for r in rows]


def list_recent_jobs_for_project(
    project_id: str,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[Job]:
    _ensure_schema()
    with _conn() as c:
        rows = c.execute(
            """
            SELECT j.*
            FROM jobs j
            JOIN sessions s ON s.id = j.session_id
            WHERE s.project_id = ?
            ORDER BY j.created_at DESC
            LIMIT ? OFFSET ?
            """,
            (project_id, limit, offset),
        ).fetchall()
    return [Job(**dict(r)) for r in rows]


def count_jobs() -> int:
    """T-B-18 — total pour la pagination Page[T]."""
    _ensure_schema()
    with _conn() as c:
        row = c.execute("SELECT COUNT(*) FROM jobs").fetchone()
    return int(row[0]) if row else 0


def count_jobs_for_project(project_id: str) -> int:
    _ensure_schema()
    with _conn() as c:
        row = c.execute(
            """
            SELECT COUNT(*)
            FROM jobs j
            JOIN sessions s ON s.id = j.session_id
            WHERE s.project_id = ?
            """,
            (project_id,),
        ).fetchone()
    return int(row[0]) if row else 0


def delete_job(job_id: str) -> bool:
    """Delete a job row. Artifacts are owned by callers."""
    _ensure_schema()
    with _conn() as c:
        cur = c.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
        return bool(cur.rowcount > 0)


def job_to_dict(j: Job) -> dict[str, Any]:
    return asdict(j)
