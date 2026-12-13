"""Connexions SQLite metadata centralisées (audit P1, phase 4.4-lite).

Quatre workers gunicorn, Celery beat et les workers écrivent dans la même
base metadata. Sans stratégie de contention, le journal rollback par
défaut fait qu'un writer bloque tous les readers → ``database is locked``
sporadiques sous charge. Chaque connexion passe donc ici :

- ``journal_mode=WAL`` : lecteurs et écrivain concurrents (persistant par
  fichier, idempotent à re-poser à chaque connexion).
- ``busy_timeout=5000`` : une connexion attend jusqu'à 5 s au lieu
  d'échouer immédiatement quand un writer tient le verrou.
- ``synchronous=NORMAL`` : appairage recommandé avec WAL (fsync au
  checkpoint, pas à chaque commit).

La migration vers PostgreSQL (plan phase 4) reste la cible pour un vrai
SaaS multi-instance — ceci est la mesure d'attente mono-hôte.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import cast

from logs_analyzer.config import get_settings, metadata_db_path
from logs_analyzer.db.dialect import Dialect, dialect_from_url

BUSY_TIMEOUT_MS = 5000


def metadata_dialect() -> Dialect:
    """Dialecte de la base metadata (SQLite par défaut, phase 4.4).

    Source unique pour la couche d'abstraction : les helpers de dialecte
    (``rewrite_placeholders``, ``upsert_sql``, ``column_exists``…) et le
    futur backend d'exécution s'y réfèrent.
    """
    return dialect_from_url(get_settings().metadata_db_url)


def connect_metadata(path: str | Path | None = None) -> sqlite3.Connection:
    """Ouvre la DB metadata (ou ``path``) avec WAL + busy_timeout posés.

    Si ``metadata_db_url`` désigne PostgreSQL (phase 4.4), renvoie un
    adaptateur psycopg (``db.pg_backend.PgConnection``) qui expose le
    sous-ensemble de l'API ``sqlite3.Connection`` dont dépend la couche
    metadata. Le ``cast`` assume ce duck-typing sans propager une union de
    types à travers les ~21 sites d'appel (annotés ``sqlite3.Connection``) ;
    ``path`` est alors ignoré (la cible vient de l'URL).
    """
    settings = get_settings()
    if dialect_from_url(settings.metadata_db_url) is Dialect.POSTGRES:
        from logs_analyzer.db import pg_backend

        return cast("sqlite3.Connection", pg_backend.connect(settings.metadata_db_url))
    target = str(path) if path is not None else str(metadata_db_path())
    conn = sqlite3.connect(target, timeout=BUSY_TIMEOUT_MS / 1000)
    try:
        conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS};")
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
    except sqlite3.Error:
        # FS exotique / DB read-only : la connexion reste utilisable
        # avec les défauts SQLite, on ne bloque pas l'appelant.
        pass
    return conn
