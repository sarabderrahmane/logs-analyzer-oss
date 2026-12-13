"""T-B-57 — Migration meta 0017 : ``log_sources``.

Source de logs distante enregistrée au niveau d'un projet et réutilisable
par plusieurs sessions. Stocke la config brute chiffrée (Fernet) — clés
d'API S3 / GCS / SAS Azure / mots de passe SFTP n'ont rien à faire en
clair dans la DB metadata.

Champs :
- ``kind`` : ``s3`` | ``gcs`` | ``az`` | ``sftp`` | ``http`` |
  ``cloudflare_logpush`` (V1 implémente seulement ``s3``).
- ``config_encrypted`` : JSON chiffré (Fernet) sérialisant le dict de
  config. Décodé seulement par le worker au moment du pull.
- ``cursor`` : opaque, géré par le connecteur (ex. ``last_key`` pour
  S3, ``last_modified`` pour HTTP). Permet l'ingestion delta sans
  re-télécharger les fichiers déjà ingérés.
- ``default_session_id`` : session vers laquelle un tick automatique
  envoie ses fichiers. NULL → l'opérateur déclenche manuellement
  ``ingest_remote_task(source_id, session_id)``.
"""

from __future__ import annotations

import sqlite3


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS log_sources (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            name TEXT NOT NULL,
            config_encrypted TEXT NOT NULL,
            cursor TEXT,
            enabled INTEGER NOT NULL DEFAULT 1,
            default_session_id TEXT,
            last_run_at TEXT,
            last_error TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_log_sources_project
            ON log_sources(project_id);
        CREATE INDEX IF NOT EXISTS idx_log_sources_enabled
            ON log_sources(enabled);
        """
    )
