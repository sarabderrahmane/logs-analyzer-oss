"""T-B-57 — Registry des log sources distantes (CRUD + chiffrement I/O).

Une *log source* représente un endpoint distant (S3 bucket / GCS / Azure
Blob / SFTP / endpoint HTTP / Cloudflare Logpush) depuis lequel les
workers vont périodiquement (ou à la demande) pull des fichiers de logs
pour les ingérer.

Boundary chiffrement :

- ``create``, ``update`` : reçoivent la config en clair (dict Python),
  la chiffrent avec :func:`secret_box.encrypt_json` avant l'INSERT.
- ``get_decrypted_config`` : seul accesseur qui rend la config en clair.
  Réservé au worker au moment de pull les fichiers.
- ``get``, ``list_for_project`` : retournent un :class:`LogSource` qui
  n'expose **jamais** la config en clair (champ ``config_redacted`` qui
  liste seulement les clés présentes, pas leurs valeurs).

Kinds supportés en V1 :

- ``s3`` (acceptance T-B-57)
- ``gcs``, ``az``, ``sftp``, ``http``, ``cloudflare_logpush`` :
  enregistrables mais le connecteur n'est pas câblé (le worker lèvera
  ``NotImplementedError``). Permet de figer le schéma SQLite tôt et
  d'éviter une seconde migration quand T-B-58 atterrira.
"""

from __future__ import annotations

import sqlite3
import uuid as uuidlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from logs_analyzer.migrations import apply_metadata_migrations
from logs_analyzer.migrations_meta import apply_meta_migrations
from logs_analyzer.services.secret_box import decrypt_json, encrypt_json
from logs_analyzer.sqlite_util import connect_metadata

LogSourceKind = Literal[
    "s3",
    "gcs",
    "az",
    "sftp",
    "http",
    "cloudflare_logpush",
]

SUPPORTED_KINDS: tuple[LogSourceKind, ...] = (
    "s3",
    "gcs",
    "az",
    "sftp",
    "http",
    "cloudflare_logpush",
)


class LogSourceNotFoundError(LookupError):
    """Aucune source pour cet ``id`` / projet."""


@dataclass(frozen=True)
class LogSource:
    """Vue *publique* d'une source. Pas de credentials, jamais."""

    id: str
    project_id: str
    kind: str
    name: str
    enabled: bool
    default_session_id: str | None
    cursor: str | None
    last_run_at: str | None
    last_error: str | None
    created_at: str
    updated_at: str
    config_keys: tuple[str, ...]
    """Clés présentes dans la config chiffrée (ex. ``('bucket', 'prefix',
    'aws_access_key_id', 'aws_secret_access_key')``). Permet à l'UI
    d'afficher ce qu'on a sans révéler les secrets."""


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ensure_schema(conn: sqlite3.Connection) -> None:
    """Idempotent — applique les migrations metadata + meta.

    Vérifie d'abord la présence de ``log_sources`` pour skipper l'overhead
    quand le schéma est déjà installé. Si absente, applique tout le
    pipeline (les migrations sont idempotentes côté SQLite : ``CREATE
    TABLE IF NOT EXISTS`` + table ``_schema_version_meta``)."""
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'log_sources'"
    ).fetchone()
    if row is not None:
        return
    apply_metadata_migrations(conn)
    apply_meta_migrations(conn)


@contextmanager
def _conn() -> Iterator[sqlite3.Connection]:
    conn = connect_metadata()
    conn.row_factory = sqlite3.Row
    try:
        _ensure_schema(conn)
        yield conn
        conn.commit()
    finally:
        conn.close()


def _row_to_source(row: sqlite3.Row) -> LogSource:
    # Pour ``config_keys``, on déchiffre et on ne garde que les clés. Si
    # la clé de chiffrement n'est pas configurée (cas d'un opérateur qui
    # liste avant d'avoir injecté la key), on retourne un tuple vide
    # plutôt que de propager l'erreur — l'UI doit pouvoir afficher la
    # liste avec un badge "encrypted".
    try:
        cfg = decrypt_json(row["config_encrypted"])
        keys: tuple[str, ...] = tuple(sorted(cfg.keys()))
    except Exception:
        keys = ()
    return LogSource(
        id=row["id"],
        project_id=row["project_id"],
        kind=row["kind"],
        name=row["name"],
        enabled=bool(row["enabled"]),
        default_session_id=row["default_session_id"],
        cursor=row["cursor"],
        last_run_at=row["last_run_at"],
        last_error=row["last_error"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        config_keys=keys,
    )


def create_source(
    *,
    project_id: str,
    kind: str,
    name: str,
    config: dict[str, Any],
    default_session_id: str | None = None,
    enabled: bool = True,
) -> LogSource:
    if kind not in SUPPORTED_KINDS:
        raise ValueError(f"unsupported log source kind: {kind!r}")
    if not name:
        raise ValueError("name must not be empty")
    sid = str(uuidlib.uuid4())
    now = _now()
    ciphertext = encrypt_json(config)
    with _conn() as c:
        c.execute(
            """
            INSERT INTO log_sources
                (id, project_id, kind, name, config_encrypted, cursor,
                 enabled, default_session_id, last_run_at, last_error,
                 created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, NULL, ?, ?, NULL, NULL, ?, ?)
            """,
            (
                sid,
                project_id,
                kind,
                name,
                ciphertext,
                int(enabled),
                default_session_id,
                now,
                now,
            ),
        )
        row = c.execute("SELECT * FROM log_sources WHERE id = ?", (sid,)).fetchone()
    assert row is not None
    return _row_to_source(row)


def get_source(source_id: str) -> LogSource:
    with _conn() as c:
        row = c.execute("SELECT * FROM log_sources WHERE id = ?", (source_id,)).fetchone()
    if row is None:
        raise LogSourceNotFoundError(source_id)
    return _row_to_source(row)


def get_decrypted_config(source_id: str) -> dict[str, Any]:
    """Réservé au worker. Déchiffre la config et retourne le dict en clair.
    Lève :exc:`LogSourceNotFoundError` ou :exc:`SecretDecryptError`."""
    with _conn() as c:
        row = c.execute(
            "SELECT config_encrypted FROM log_sources WHERE id = ?",
            (source_id,),
        ).fetchone()
    if row is None:
        raise LogSourceNotFoundError(source_id)
    return decrypt_json(row["config_encrypted"])


def list_for_project(project_id: str) -> list[LogSource]:
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM log_sources WHERE project_id = ? ORDER BY created_at DESC",
            (project_id,),
        ).fetchall()
    return [_row_to_source(r) for r in rows]


def delete_source(source_id: str) -> bool:
    with _conn() as c:
        cur = c.execute("DELETE FROM log_sources WHERE id = ?", (source_id,))
        return cur.rowcount > 0


def update_cursor(source_id: str, cursor: str | None) -> None:
    """Persiste le cursor renvoyé par le connecteur après un pull réussi."""
    with _conn() as c:
        c.execute(
            "UPDATE log_sources SET cursor = ?, last_run_at = ?, last_error = NULL, "
            "updated_at = ? WHERE id = ?",
            (cursor, _now(), _now(), source_id),
        )


def record_error(source_id: str, error: str) -> None:
    """Trace la dernière erreur (tronquée 500 chars) sans toucher au cursor."""
    with _conn() as c:
        c.execute(
            "UPDATE log_sources SET last_error = ?, last_run_at = ?, updated_at = ? WHERE id = ?",
            (error[:500], _now(), _now(), source_id),
        )


def set_enabled(source_id: str, enabled: bool) -> None:
    with _conn() as c:
        c.execute(
            "UPDATE log_sources SET enabled = ?, updated_at = ? WHERE id = ?",
            (int(enabled), _now(), source_id),
        )
