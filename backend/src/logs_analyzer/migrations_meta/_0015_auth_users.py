"""Migration meta 0015 — table ``auth_users`` (T-B-50 multi-users).

Avant cette migration, T-B-50 ne supportait qu'un admin unique défini en
config (``ADMIN_EMAIL`` + ``ADMIN_PASSWORD_ARGON2``). Cette table permet :

- Plusieurs comptes administrables via ``POST /auth/users`` (admin-only).
- Soft-delete via ``enabled = 0``.
- RBAC : le ``role`` est mappé sur un ensemble de scopes par
  ``middleware/auth.py::_ROLE_SCOPES`` — ``admin`` = ``{*}`` (super),
  ``editor`` = lecture + écriture sessions + SQL read, ``viewer`` =
  lecture sessions seule. Les routes admin-only (``/auth/users``, DELETE
  session) s'appuient en plus sur ``require_role("admin")``.

L'admin défini en env (``ADMIN_EMAIL``) reste valide en fallback **uniquement
si son email n'existe pas dans la DB** — protège contre le lock-out en cas
de suppression accidentelle, mais respecte la table comme source of truth.
"""

from __future__ import annotations

import sqlite3


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS auth_users (
            id               TEXT PRIMARY KEY,
            email            TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_argon2  TEXT NOT NULL,
            role             TEXT NOT NULL DEFAULT 'viewer',
            enabled          INTEGER NOT NULL DEFAULT 1,
            created_at       TEXT NOT NULL,
            updated_at       TEXT NOT NULL
        );
        -- Lookup primaire pour le login : email + enabled (filtre direct).
        CREATE INDEX IF NOT EXISTS idx_auth_users_email_enabled
          ON auth_users(email, enabled);
        """
    )
