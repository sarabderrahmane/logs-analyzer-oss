"""T-B-14 — Système de migrations versionnées (DuckDB & SQLite metadata).

Pattern minimaliste, sans ORM :
- Chaque migration = module `NNNN_<slug>.py` exposant deux fonctions :
  ``def up_duckdb(conn) -> None`` ET/OU ``def up_sqlite(conn) -> None``.
- Numérotation 4 chiffres (0001, 0002...). L'ordre alphabétique = ordre
  d'application.
- Une table ``_schema_version`` (numéro entier) maintenue par dialect.
- Le runner :
  - SQLite metadata : `apply_metadata_migrations()` au lifespan startup.
  - DuckDB session : `apply_session_migrations(conn)` à l'ouverture write
    de chaque session.

V1 stocke les migrations comme code Python (pas SQL pur) → permet des
transformations arbitraires (CTAS, ré-encodage de hashs, etc.) tout en
restant lisible.
"""

from __future__ import annotations

from logs_analyzer.migrations.runner import (
    DUCKDB_MIGRATIONS,
    SQLITE_MIGRATIONS,
    apply_metadata_migrations,
    apply_session_migrations,
    current_duckdb_version,
    current_sqlite_version,
)

__all__ = [
    "DUCKDB_MIGRATIONS",
    "SQLITE_MIGRATIONS",
    "apply_metadata_migrations",
    "apply_session_migrations",
    "current_duckdb_version",
    "current_sqlite_version",
]
