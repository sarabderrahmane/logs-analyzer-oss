"""Migration meta 0010 — propriete GSC + GA4 lie a une session.

Persiste le choix de l'utilisateur "cette session pointe sur tel siteUrl
GSC + tel propertyId GA4". Les credentials Google (Service Account) ne
sont PAS stockes ici — ils sont charges depuis le JSON SA monte en
read-only (cf. ``services/google_credentials.py``).
"""

from __future__ import annotations

import sqlite3

from logs_analyzer.db.dialect import column_exists
from logs_analyzer.sqlite_util import metadata_dialect


def up_sqlite(conn: sqlite3.Connection) -> None:
    dialect = metadata_dialect()
    # Format GSC : "sc-domain:example.com" ou "https://example.com/" — on
    # stocke la valeur brute retournee par GSC (siteUrl).
    if not column_exists(conn, "sessions", "gsc_property", dialect):
        conn.execute("ALTER TABLE sessions ADD COLUMN gsc_property TEXT")
    # GA4 propertyId numerique (ex : "395120145").
    if not column_exists(conn, "sessions", "ga4_property_id", dialect):
        conn.execute("ALTER TABLE sessions ADD COLUMN ga4_property_id TEXT")
