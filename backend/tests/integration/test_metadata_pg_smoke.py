"""Phase 4.4 étape 2b — smoke PostgreSQL de la couche metadata.

Ce test ne tourne QUE lorsque ``METADATA_DB_URL`` pointe sur PostgreSQL
(job CI dédié avec un service ``postgres``). En local / dans le job backend
par défaut, il est *skippé* — la metadata reste SQLite.

Il prouve le chemin PostgreSQL de bout en bout : application des deux jeux
de migrations (schéma principal + transverse) puis exercice des
constructions que l'adaptateur ``db/pg_backend.py`` doit traduire ou
supporter :

- ``INTEGER PRIMARY KEY AUTOINCREMENT`` (table ``audit_log``) → identité ;
- ``INSERT OR IGNORE`` (tenancy) → ``ON CONFLICT DO NOTHING`` ;
- ``COLLATE NOCASE`` (``auth_users.email``) → collation ICU non déterministe ;
- ``Row`` accessible par index ET par nom de colonne.
"""

from __future__ import annotations

import os

import pytest

_PG = os.environ.get("METADATA_DB_URL", "").startswith(("postgres://", "postgresql"))

pytestmark = pytest.mark.skipif(
    not _PG,
    reason="METADATA_DB_URL non-PostgreSQL : smoke PG ignoré (SQLite par défaut)",
)


def _clear_settings_cache() -> None:
    from logs_analyzer.config import get_settings

    get_settings.cache_clear()


def test_pg_metadata_end_to_end() -> None:
    _clear_settings_cache()

    from logs_analyzer.db.dialect import Dialect
    from logs_analyzer.migrations.runner import apply_metadata_migrations
    from logs_analyzer.migrations_meta import apply_meta_migrations
    from logs_analyzer.sqlite_util import connect_metadata, metadata_dialect

    assert metadata_dialect() is Dialect.POSTGRES

    conn = connect_metadata()
    try:
        # Schéma principal (sessions, audit_log AUTOINCREMENT, jobs) puis
        # transverse (tenancy, auth_users COLLATE NOCASE, segments…).
        apply_metadata_migrations(conn)
        apply_meta_migrations(conn)

        # 1) AUTOINCREMENT : insertion sans id, l'identité se remplit seule.
        conn.execute(
            "INSERT INTO audit_log (ts, actor, action, target_type, target_id, "
            "payload_json) VALUES (?, ?, ?, ?, ?, ?)",
            ("2026-01-01T00:00:00Z", "tester", "pg.smoke", "thing", "t1", "{}"),
        )
        conn.commit()
        row = conn.execute("SELECT id FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
        assert row is not None
        assert int(row[0]) >= 1

        # 2) INSERT OR IGNORE : le user système existe déjà (migration 0005) ;
        #    ré-insérer la même clé ne doit pas lever.
        conn.execute(
            "INSERT OR IGNORE INTO users (id, email, role, created_at, updated_at) "
            "VALUES (?, ?, 'admin', ?, ?)",
            (
                "00000000-0000-0000-0000-000000000001",
                "system@local",
                "2026-01-01T00:00:00Z",
                "2026-01-01T00:00:00Z",
            ),
        )
        conn.commit()

        # 3) COLLATE NOCASE : recherche insensible à la casse sur l'email.
        conn.execute(
            "INSERT INTO auth_users (id, email, password_argon2, role, enabled, "
            "created_at, updated_at) VALUES (?, ?, ?, 'viewer', 1, ?, ?)",
            (
                "u-nocase",
                "Mixed@Case.Test",
                "x",
                "2026-01-01T00:00:00Z",
                "2026-01-01T00:00:00Z",
            ),
        )
        conn.commit()
        hit = conn.execute(
            "SELECT id FROM auth_users WHERE email = ?", ("mixed@case.test",)
        ).fetchone()
        assert hit is not None
        assert hit["id"] == "u-nocase"

        # 4) Row hybride : accès par index ET par clé (comme sqlite3.Row).
        r = conn.execute("SELECT id, email FROM auth_users WHERE id = ?", ("u-nocase",)).fetchone()
        assert r is not None
        assert r[0] == "u-nocase"
        assert r["email"] == "Mixed@Case.Test"
    finally:
        conn.close()
