"""Phase 6.6 étape 3 — partage sécurisé du rapport (lien court).

Crée un SNAPSHOT HTML du rapport de session sous un token court non
devinable, avec expiration. Le rapport est figé au partage — l'ouvrir
plus tard renvoie l'état d'origine, pas des chiffres recalculés.

Accès : le token est une capability, mais la lecture reste derrière
l'auth (comme ``shared_views``, 5.7) et bornée à la session. « Sécurisé »
= token opaque + expiration + traçabilité, pas exposition publique.
"""

from __future__ import annotations

import secrets
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog

from logs_analyzer.services.report_html import render_html_report
from logs_analyzer.sqlite_util import connect_metadata

log = structlog.get_logger()

_MAX_TTL_DAYS = 365


class SharedReportError(ValueError):
    """Paramètre de partage invalide (mappé en 422)."""


class SharedReportExpired(RuntimeError):
    """Lien de partage expiré (mappé en 410)."""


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


def _purge_expired(conn: sqlite3.Connection) -> None:
    conn.execute(
        "DELETE FROM shared_reports WHERE expires_at IS NOT NULL AND expires_at < ?",
        (_now(),),
    )


def create_share(
    session_id: str, *, ttl_days: int | None, created_by: str | None
) -> dict[str, Any]:
    """Fige le rapport courant sous un token. Retourne {id, expires_at}."""
    if ttl_days is not None and not (1 <= ttl_days <= _MAX_TTL_DAYS):
        raise SharedReportError(f"ttl_days must be in [1, {_MAX_TTL_DAYS}] or null")
    html = render_html_report(session_id)
    token = secrets.token_urlsafe(8)
    now = _now()
    expires_at = (
        (datetime.now(UTC) + timedelta(days=ttl_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        if ttl_days is not None
        else None
    )
    with _conn() as conn:
        _purge_expired(conn)
        conn.execute(
            "INSERT INTO shared_reports (id, session_id, html, created_by, created_at, expires_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (token, session_id, html, created_by, now, expires_at),
        )
    log.info("shared_report.created", session_id=session_id, token=token, expires_at=expires_at)
    return {"id": token, "created_at": now, "expires_at": expires_at}


def resolve_share(session_id: str, token: str) -> str:
    """Retourne le HTML figé. None-safe : lève KeyError/SharedReportExpired."""
    with _conn() as conn:
        row = conn.execute(
            "SELECT html, expires_at FROM shared_reports WHERE id = ? AND session_id = ?",
            (token, session_id),
        ).fetchone()
    if row is None:
        raise KeyError(token)
    if row["expires_at"] is not None and row["expires_at"] < _now():
        raise SharedReportExpired(token)
    return str(row["html"])


def revoke_share(session_id: str, token: str) -> bool:
    with _conn() as conn:
        cur = conn.execute(
            "DELETE FROM shared_reports WHERE id = ? AND session_id = ?",
            (token, session_id),
        )
        return cur.rowcount > 0
