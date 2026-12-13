"""Migration meta 0019 — memberships par projet (audit P1, phase 4.3 étape 1).

L'audit relève que les JWT sont explicitement cross-tenant. Cette table
lie un utilisateur JWT (par email, la clé d'identité du ``sub`` des
tokens) à un ou plusieurs projets :

- Un user **admin** reste global (les memberships ne s'appliquent pas).
- Un user non-admin **avec au moins un membership** ne voit que les
  sessions/projets dont il est membre.
- Un user non-admin **sans membership** garde le comportement historique
  cross-tenant — compat MVP single-admin, aucune installation existante
  ne change de comportement tant qu'aucun membership n'est créé.

Le ``role`` par projet est stocké dès maintenant (viewer/editor) mais la
granularité rôle-par-projet sera exploitée en phase 4.3 étape 2 — V1 :
présence d'un membership = accès au projet.
"""

from __future__ import annotations

import sqlite3


def up_sqlite(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS project_memberships (
            id          TEXT PRIMARY KEY,
            user_email  TEXT NOT NULL COLLATE NOCASE,
            project_id  TEXT NOT NULL,
            role        TEXT NOT NULL DEFAULT 'viewer',
            created_at  TEXT NOT NULL,
            UNIQUE (user_email, project_id),
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_memberships_email
          ON project_memberships(user_email);
        CREATE INDEX IF NOT EXISTS idx_memberships_project
          ON project_memberships(project_id);
        """
    )
