"""Metadata SQLite : liste des sessions, infos de base, statut."""

from __future__ import annotations

import sqlite3
import uuid as uuidlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from logs_analyzer.migrations import apply_metadata_migrations
from logs_analyzer.sqlite_util import connect_metadata


@dataclass
class Session:
    id: str
    label: str
    site_url: str
    status: str  # 'created', 'processing', 'processed', 'failed'
    created_at: str
    updated_at: str
    file_name: str | None = None
    window_start: str | None = None
    window_end: str | None = None
    total_hits: int | None = None
    googlebot_hits: int | None = None
    ai_bot_hits: int | None = None
    spoofed_hits: int | None = None
    error: str | None = None
    project_id: str | None = None  # T-B-49 — multi-tenancy
    # Phase 1 — lien avec crawl CrawlObserver auto-declenche a l'upload.
    crawlobserver_session_id: str | None = None
    crawlobserver_status: str | None = None
    # Phase 2 / 3 — GSC + GA4 properties choisies par l'utilisateur.
    gsc_property: str | None = None
    ga4_property_id: str | None = None
    uploaded_bytes: int = 0


class UploadQuotaExceeded(ValueError):
    def __init__(self, *, scope: str, used: int, incoming: int, limit: int) -> None:
        self.scope = scope
        self.used = used
        self.incoming = incoming
        self.limit = limit
        super().__init__(f"{scope} upload quota exceeded ({used + incoming} > {limit} bytes)")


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


def init_db() -> None:
    """Crée / met à jour le schéma SQLite metadata via le runner T-B-14.

    T-B-49 : applique aussi les migrations meta (schedules, views,
    insights, annotations, **tenancy**) pour que la table ``projects`` /
    colonne ``sessions.project_id`` existent dès le premier accès.
    """
    from logs_analyzer.migrations_meta import apply_meta_migrations

    with _conn() as c:
        apply_metadata_migrations(c)
        apply_meta_migrations(c)


def create_session(*, label: str, site_url: str, project_id: str | None = None) -> Session:
    """Crée une session.

    T-B-49 — si ``project_id`` est ``None``, assigne implicitement la
    session au projet ``default`` (rétrocompat des 419 tests Phase 0-3).
    """
    init_db()
    # Resolution paresseuse du projet default pour ne pas générer une
    # dépendance circulaire à l'import.
    if project_id is None:
        try:
            from logs_analyzer.services import tenancy

            project_id = tenancy.get_default_project_id()
        except Exception:
            # Migrations meta pas encore appliquées (boot précoce) → laisse
            # NULL ; le lifespan corrige par la suite.
            project_id = None
    sid = str(uuidlib.uuid4())
    now = _now()
    sess = Session(
        id=sid,
        label=label,
        site_url=site_url,
        status="created",
        created_at=now,
        updated_at=now,
        project_id=project_id,
    )
    with _conn() as c:
        # Détecte si la colonne project_id existe (migration appliquée).
        cols = {row[1] for row in c.execute("PRAGMA table_info(sessions)").fetchall()}
        if "project_id" in cols:
            c.execute(
                """INSERT INTO sessions
                   (id, label, site_url, status, created_at, updated_at, project_id,
                    uploaded_bytes)
                   VALUES (?, ?, ?, 'created', ?, ?, ?, 0)""",
                (sid, label, site_url, now, now, project_id),
            )
        else:
            c.execute(
                """INSERT INTO sessions (id, label, site_url, status, created_at, updated_at)
                   VALUES (?, ?, ?, 'created', ?, ?)""",
                (sid, label, site_url, now, now),
            )
    return sess


def get_session(session_id: str) -> Session | None:
    init_db()
    with _conn() as c:
        row = c.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
    if not row:
        return None
    return Session(**dict(row))


def _project_filter(
    project_id: str | None,
    project_ids: list[str] | None,
) -> tuple[str, tuple[str, ...]]:
    """Fragment WHERE pour le scoping projet (clé projet OU memberships JWT)."""
    if project_id is not None:
        return "WHERE project_id = ?", (project_id,)
    if project_ids is not None:
        if not project_ids:
            # Restreint mais membre de rien : ensemble vide explicite.
            return "WHERE 1 = 0", ()
        placeholders = ", ".join(["?"] * len(project_ids))
        return f"WHERE project_id IN ({placeholders})", tuple(project_ids)
    return "", ()


def list_sessions(
    *,
    limit: int = 50,
    offset: int = 0,
    project_id: str | None = None,
    project_ids: list[str] | None = None,
) -> list[Session]:
    """``project_id`` : scoping clé projet (un seul). ``project_ids`` :
    scoping memberships JWT (phase 4.3 étape 1) — ``None`` = non restreint."""
    init_db()
    where, params = _project_filter(project_id, project_ids)
    with _conn() as c:
        rows = c.execute(
            f"SELECT * FROM sessions {where} "  # noqa: S608 — fragment à placeholders construit ci-dessus
            "ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (*params, limit, offset),
        ).fetchall()
    return [Session(**dict(r)) for r in rows]


def count_sessions(
    *,
    project_id: str | None = None,
    project_ids: list[str] | None = None,
) -> int:
    """T-B-18 — total pour la pagination Page[T]."""
    init_db()
    where, params = _project_filter(project_id, project_ids)
    with _conn() as c:
        row = c.execute(
            f"SELECT COUNT(*) FROM sessions {where}",  # noqa: S608 — fragment à placeholders
            params,
        ).fetchone()
    return int(row[0]) if row else 0


def session_uploaded_bytes(session_id: str) -> int:
    init_db()
    with _conn() as c:
        row = c.execute(
            "SELECT COALESCE(uploaded_bytes, 0) FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
    return int(row[0]) if row else 0


def project_uploaded_bytes(project_id: str) -> int:
    init_db()
    with _conn() as c:
        row = c.execute(
            """
            SELECT COALESCE(SUM(COALESCE(uploaded_bytes, 0)), 0)
            FROM sessions
            WHERE project_id = ?
            """,
            (project_id,),
        ).fetchone()
    return int(row[0]) if row else 0


def add_session_uploaded_bytes(session_id: str, size_bytes: int) -> int:
    """Ajoute un upload accepte au compteur de la session et retourne le total."""
    init_db()
    with _conn() as c:
        c.execute(
            """
            UPDATE sessions
            SET uploaded_bytes = COALESCE(uploaded_bytes, 0) + ?,
                updated_at = ?
            WHERE id = ?
            """,
            (int(size_bytes), _now(), session_id),
        )
        row = c.execute(
            "SELECT COALESCE(uploaded_bytes, 0) FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
    return int(row[0]) if row else 0


def reserve_session_upload_bytes(
    session_id: str,
    size_bytes: int,
    *,
    max_session_upload_bytes: int = 0,
    max_project_upload_bytes: int = 0,
) -> tuple[int, int]:
    """Reserve un upload accepte et retourne (session_total, project_total).

    Les limites a 0 sont ignorees. La transaction immediate reduit le risque
    de depassement par uploads concurrents sur le meme projet.
    """
    init_db()
    incoming = int(size_bytes)
    with _conn() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT project_id, COALESCE(uploaded_bytes, 0) FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        if row is None:
            raise ValueError(f"session not found: {session_id}")
        project_id = row["project_id"]
        session_used = int(row[1] or 0)
        if max_session_upload_bytes and session_used + incoming > max_session_upload_bytes:
            raise UploadQuotaExceeded(
                scope="session",
                used=session_used,
                incoming=incoming,
                limit=max_session_upload_bytes,
            )

        project_used = 0
        if project_id:
            project_row = c.execute(
                """
                SELECT COALESCE(SUM(COALESCE(uploaded_bytes, 0)), 0)
                FROM sessions
                WHERE project_id = ?
                """,
                (project_id,),
            ).fetchone()
            project_used = int(project_row[0] or 0) if project_row else 0
            if max_project_upload_bytes and project_used + incoming > max_project_upload_bytes:
                raise UploadQuotaExceeded(
                    scope="project",
                    used=project_used,
                    incoming=incoming,
                    limit=max_project_upload_bytes,
                )

        session_total = session_used + incoming
        c.execute(
            """
            UPDATE sessions
            SET uploaded_bytes = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (session_total, _now(), session_id),
        )
    return session_total, project_used + incoming


def update_session(session_id: str, **fields: Any) -> None:
    if not fields:
        return
    fields["updated_at"] = _now()
    cols = ", ".join(f"{k} = ?" for k in fields)
    init_db()
    with _conn() as c:
        # cols = whitelist de noms de colonnes (kwargs Python), valeurs paramétrées
        sql = f"UPDATE sessions SET {cols} WHERE id = ?"  # noqa: S608
        c.execute(sql, (*fields.values(), session_id))


def delete_session(session_id: str) -> None:
    init_db()
    with _conn() as c:
        c.execute("DELETE FROM sessions WHERE id = ?", (session_id,))


def session_to_dict(s: Session) -> dict[str, Any]:
    return asdict(s)
