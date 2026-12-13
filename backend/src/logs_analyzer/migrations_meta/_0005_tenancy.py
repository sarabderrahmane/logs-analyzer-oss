"""Migration meta 0005 — multi-tenancy (T-B-49).

Introduit la notion de **projet** comme conteneur logique des sessions :
- ``users(id, email, role, created_at)``
- ``projects(id, slug, name, owner_id, created_at)``
- ``api_keys(id, hashed_key_prefix, hashed_key, project_id, scopes,
  expires_at, created_at)``

⚠️  BREAKING : ajoute ``sessions.project_id`` (FK projects, ON DELETE
SET NULL pour ne pas perdre les sessions à la suppression d'un projet).

La migration crée automatiquement un projet ``default`` (slug="default")
détenu par un user système ``system@local``, et y rattache toutes les
sessions existantes. Les opérations ultérieures qui n'indiquent pas de
projet retombent implicitement sur ce projet (rétrocompat des 419 tests
Phase 0-3).
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

from logs_analyzer.db.dialect import column_exists
from logs_analyzer.sqlite_util import metadata_dialect


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            email TEXT NOT NULL UNIQUE,
            role TEXT NOT NULL DEFAULT 'viewer',
            password_hash TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            slug TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            owner_id TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE SET NULL
        );
        CREATE INDEX IF NOT EXISTS idx_projects_slug ON projects(slug);

        CREATE TABLE IF NOT EXISTS api_keys (
            id TEXT PRIMARY KEY,
            hashed_key_prefix TEXT NOT NULL,
            hashed_key TEXT NOT NULL,
            project_id TEXT NOT NULL,
            scopes TEXT NOT NULL DEFAULT '',
            expires_at TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_api_keys_project ON api_keys(project_id);
        CREATE INDEX IF NOT EXISTS idx_api_keys_prefix ON api_keys(hashed_key_prefix);
        """
    )

    # Crée le user système + projet default si n'existent pas encore.
    now = _now()
    system_user_id = "00000000-0000-0000-0000-000000000001"
    default_project_id = "00000000-0000-0000-0000-000000000002"

    conn.execute(
        "INSERT OR IGNORE INTO users (id, email, role, created_at, updated_at) "
        "VALUES (?, ?, 'admin', ?, ?)",
        (system_user_id, "system@local", now, now),
    )
    conn.execute(
        "INSERT OR IGNORE INTO projects (id, slug, name, owner_id, created_at, updated_at) "
        "VALUES (?, 'default', 'Default project', ?, ?, ?)",
        (default_project_id, system_user_id, now, now),
    )

    # Ajoute la colonne project_id sur sessions si elle n'existe pas.
    if not column_exists(conn, "sessions", "project_id", metadata_dialect()):
        conn.execute("ALTER TABLE sessions ADD COLUMN project_id TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_project ON sessions(project_id)")

    # Rattache toutes les sessions existantes au projet default.
    conn.execute(
        "UPDATE sessions SET project_id = ? WHERE project_id IS NULL OR project_id = ''",
        (default_project_id,),
    )

    # Si la table d'API keys est vide on n'y touche pas — la liste
    # ``Settings.api_keys`` reste source de vérité pour le mode legacy.
