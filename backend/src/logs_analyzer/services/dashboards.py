"""Dashboards service — persistence serveur (Phase G).

Remplace le localStorage du `DashboardComposer` pour partager des
dashboards en équipe et exposer un lien public en lecture seule.

Le ``share_token`` est généré via ``secrets.token_urlsafe(32)`` (256 bits
d'entropie). Il peut être révoqué + rouvert (rotate) à la demande.
"""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
import uuid as uuidlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

import structlog

from logs_analyzer.sqlite_util import connect_metadata

log = structlog.get_logger()


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------


@dataclass
class Dashboard:
    id: str
    project_id: str | None
    session_id: str | None
    name: str
    slug: str | None
    layout: dict[str, Any]
    share_token: str | None
    created_by: str | None
    created_at: str
    updated_at: str

    def to_dict(self, *, include_token: bool = True) -> dict[str, Any]:
        d = asdict(self)
        if not include_token:
            d.pop("share_token", None)
        return d


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _slugify(name: str) -> str:
    """Slug minimaliste — lowercase + collapse non-alphanum to '-'."""
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s or "dashboard"


def _ensure_schema() -> None:
    from logs_analyzer import metadata as _metadata
    from logs_analyzer.migrations_meta import apply_meta_migrations

    _metadata.init_db()
    conn = connect_metadata()
    try:
        apply_meta_migrations(conn)
    finally:
        conn.close()


@contextmanager
def _conn() -> Iterator[sqlite3.Connection]:
    _ensure_schema()
    conn = connect_metadata()
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _row_to_dashboard(row: sqlite3.Row) -> Dashboard:
    raw_layout = row["layout_json"] or "{}"
    try:
        layout = json.loads(raw_layout)
    except json.JSONDecodeError:
        layout = {}
    return Dashboard(
        id=row["id"],
        project_id=row["project_id"],
        session_id=row["session_id"],
        name=row["name"],
        slug=row["slug"],
        layout=layout,
        share_token=row["share_token"],
        created_by=row["created_by"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


def create_dashboard(
    *,
    name: str,
    layout: dict[str, Any] | None = None,
    project_id: str | None = None,
    session_id: str | None = None,
    slug: str | None = None,
    created_by: str | None = None,
) -> Dashboard:
    if not name.strip():
        raise ValueError("name is required")
    did = str(uuidlib.uuid4())
    now = _now()
    used_slug = slug or _slugify(name)
    layout_json = json.dumps(layout or {}, separators=(",", ":"))
    with _conn() as c:
        c.execute(
            """
            INSERT INTO dashboard_layouts (
                id, project_id, session_id, name, slug, layout_json,
                share_token, created_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?, ?)
            """,
            (
                did,
                project_id,
                session_id,
                name.strip(),
                used_slug,
                layout_json,
                created_by,
                now,
                now,
            ),
        )
        row = c.execute("SELECT * FROM dashboard_layouts WHERE id = ?", (did,)).fetchone()
    assert row is not None
    return _row_to_dashboard(row)


def list_dashboards(
    *,
    project_id: str | None = None,
    session_id: str | None = None,
) -> list[Dashboard]:
    where: list[str] = []
    params: list[Any] = []
    if project_id is not None:
        where.append("project_id = ?")
        params.append(project_id)
    if session_id is not None:
        where.append("session_id = ?")
        params.append(session_id)
    sql = "SELECT * FROM dashboard_layouts"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY updated_at DESC"
    with _conn() as c:
        rows = c.execute(sql, tuple(params)).fetchall()
    return [_row_to_dashboard(r) for r in rows]


def get_dashboard(dashboard_id: str) -> Dashboard | None:
    with _conn() as c:
        row = c.execute("SELECT * FROM dashboard_layouts WHERE id = ?", (dashboard_id,)).fetchone()
    return _row_to_dashboard(row) if row else None


def get_by_share_token(token: str) -> Dashboard | None:
    """Lookup public d'un dashboard par token. Retourne None si inconnu."""
    if not token or len(token) < 16:
        return None
    with _conn() as c:
        row = c.execute(
            "SELECT * FROM dashboard_layouts WHERE share_token = ?", (token,)
        ).fetchone()
    return _row_to_dashboard(row) if row else None


def update_dashboard(dashboard_id: str, **fields: Any) -> Dashboard | None:
    if not fields:
        return get_dashboard(dashboard_id)
    allowed = {
        "name",
        "slug",
        "layout",
        "project_id",
        "session_id",
    }
    bad = set(fields) - allowed
    if bad:
        raise ValueError(f"Field(s) not updatable: {bad}")
    sql_fields: dict[str, Any] = {}
    if "layout" in fields:
        sql_fields["layout_json"] = json.dumps(fields["layout"] or {}, separators=(",", ":"))
    for k in ("name", "slug", "project_id", "session_id"):
        if k in fields:
            sql_fields[k] = fields[k]
    if "name" in fields and not (sql_fields.get("name") or "").strip():
        raise ValueError("name cannot be empty")
    sql_fields["updated_at"] = _now()
    cols = ", ".join(f"{k} = ?" for k in sql_fields)
    with _conn() as c:
        c.execute(
            f"UPDATE dashboard_layouts SET {cols} WHERE id = ?",  # noqa: S608
            (*sql_fields.values(), dashboard_id),
        )
        row = c.execute("SELECT * FROM dashboard_layouts WHERE id = ?", (dashboard_id,)).fetchone()
    return _row_to_dashboard(row) if row else None


def delete_dashboard(dashboard_id: str) -> bool:
    with _conn() as c:
        cur = c.execute("DELETE FROM dashboard_layouts WHERE id = ?", (dashboard_id,))
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Share token
# ---------------------------------------------------------------------------


def rotate_share_token(dashboard_id: str) -> Dashboard | None:
    """Génère un nouveau ``share_token`` (256 bits) et l'enregistre.

    Idempotent : appelable à plusieurs reprises pour invalider l'ancien.
    """
    token = secrets.token_urlsafe(32)
    with _conn() as c:
        existing = c.execute(
            "SELECT id FROM dashboard_layouts WHERE id = ?", (dashboard_id,)
        ).fetchone()
        if existing is None:
            return None
        c.execute(
            "UPDATE dashboard_layouts SET share_token = ?, updated_at = ? WHERE id = ?",
            (token, _now(), dashboard_id),
        )
        row = c.execute("SELECT * FROM dashboard_layouts WHERE id = ?", (dashboard_id,)).fetchone()
    return _row_to_dashboard(row) if row else None


def revoke_share_token(dashboard_id: str) -> Dashboard | None:
    with _conn() as c:
        existing = c.execute(
            "SELECT id FROM dashboard_layouts WHERE id = ?", (dashboard_id,)
        ).fetchone()
        if existing is None:
            return None
        c.execute(
            "UPDATE dashboard_layouts SET share_token = NULL, updated_at = ? WHERE id = ?",
            (_now(), dashboard_id),
        )
        row = c.execute("SELECT * FROM dashboard_layouts WHERE id = ?", (dashboard_id,)).fetchone()
    return _row_to_dashboard(row) if row else None
