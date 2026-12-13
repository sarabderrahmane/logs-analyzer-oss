"""Audit log SQLite — trace toutes les mutations API.

T-B-15 : minimum viable pour préparer la Phase 4 (multi-tenant + RGPD).
Chaque POST/PUT/PATCH/DELETE émet un événement dans la table
``audit_log``. Permet d'investiguer "qui a supprimé telle session ?",
de répondre à un right-to-erasure RGPD, et de monitorer les anomalies.

Schéma volontairement simple (pas d'ORM). La V1 stocke :
- ``actor`` : identifiant dérivé du principal de la requête
  (``user:<email>`` pour un JWT, ``api_key:<id>`` pour une clé projet,
  ``api_key:static`` pour une clé globale, ``anonymous`` en mode dev).
  Phase 4.2 (audit P1) : posé automatiquement par ``ApiKeyMiddleware``
  via :data:`current_actor` — les handlers n'ont rien à passer.
- ``payload_json`` : snapshot JSON du body/params pertinents pour rejouer
  l'action (ex. label de session créée, taille de fichier uploadé).

Les lectures (GET) ne sont *pas* tracées — sinon volume colossal.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

import structlog
from prometheus_client import Counter

from logs_analyzer.observability.metrics import REGISTRY
from logs_analyzer.sqlite_util import connect_metadata

log = structlog.get_logger()

# Phase 4.2 — acteur de la requête courante, posé par le middleware auth
# (contextvars = isolé par tâche asyncio, donc par requête). Consommé par
# :func:`record` quand l'appelant ne fournit pas d'actor explicite.
current_actor: ContextVar[str] = ContextVar("audit_actor", default="anonymous")

# Phase 4.2 — l'écriture d'audit reste best-effort (elle ne doit jamais
# bloquer la requête métier) mais ses échecs deviennent observables :
# compteur Prometheus + log error, au lieu d'un warning avalé en silence.
audit_write_failures_total = Counter(
    "audit_write_failures_total",
    "Échecs d'écriture du journal d'audit (best-effort, requête non bloquée).",
    registry=REGISTRY,
)


def actor_from_principal(principal: dict[str, Any] | None) -> str:
    """Dérive l'identifiant d'audit depuis le principal du middleware auth."""
    if not principal:
        return "anonymous"
    kind = principal.get("kind")
    if kind == "jwt":
        return f"user:{principal.get('subject') or 'unknown'}"
    if kind == "project_api_key":
        return f"api_key:{principal.get('api_key_id') or 'unknown'}"
    if kind == "static_api_key":
        return "api_key:static"
    return "anonymous"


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


def init_audit_db() -> None:
    """Compat T-B-14 : la table audit_log est créée par migration 0001.

    On délègue à ``metadata.init_db()`` pour s'assurer que les migrations
    ont bien tourné (idempotent).
    """
    from logs_analyzer import metadata as metadata_mod

    metadata_mod.init_db()


def record(
    *,
    action: str,
    target_type: str,
    target_id: str | None = None,
    actor: str | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    """Enregistre un événement d'audit.

    ``actor`` : si omis (cas normal), lu depuis :data:`current_actor` —
    posé par le middleware auth pour la requête courante. Ne passer une
    valeur explicite que hors requête HTTP (tâches système, scripts).

    Best-effort : n'est *jamais* censé bloquer la requête métier. Les
    échecs d'écriture sont comptés (``audit_write_failures_total``) et
    loggués en error pour être alertables — plus avalés en silence.
    """
    resolved_actor = actor if actor is not None else current_actor.get()
    try:
        init_audit_db()
        payload_json = json.dumps(payload, default=str) if payload else None
        with _conn() as c:
            c.execute(
                "INSERT INTO audit_log "
                "(ts, actor, action, target_type, target_id, payload_json) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (_now(), resolved_actor, action, target_type, target_id, payload_json),
            )
    except (sqlite3.Error, OSError, ValueError) as exc:
        audit_write_failures_total.inc()
        log.error(
            "audit.record_failed",
            action=action,
            target_type=target_type,
            target_id=target_id,
            actor=resolved_actor,
            error=str(exc),
        )


def query(
    *,
    actor: str | None = None,
    action: str | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """Lecture filtrée du journal (Phase 4 ouvrira un endpoint dédié)."""
    init_audit_db()
    where = []
    params: list[Any] = []
    if actor is not None:
        where.append("actor = ?")
        params.append(actor)
    if action is not None:
        where.append("action = ?")
        params.append(action)
    if target_type is not None:
        where.append("target_type = ?")
        params.append(target_type)
    if target_id is not None:
        where.append("target_id = ?")
        params.append(target_id)
    sql = "SELECT * FROM audit_log"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY id DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    with _conn() as c:
        rows = c.execute(sql, params).fetchall()
    return [dict(r) for r in rows]
