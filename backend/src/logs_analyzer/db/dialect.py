"""Phase 4.4 — abstraction de dialecte SQL pour la base metadata.

Objectif : centraliser les rares différences entre SQLite (backend
actuel) et PostgreSQL (cible SaaS multi-instance) dans un seul module
testé, plutôt que de les disséminer dans les ~25 sites d'accès metadata.

Ce module ne fait AUCUNE I/O : ce sont des fonctions pures + un helper
``column_exists`` qui prend une connexion. Étape 1 du chantier : la
fondation. Le backend d'exécution PostgreSQL (connexion psycopg + proxy
de placeholders) et la migration des requêtes services (upserts,
``datetime('now')``, ``PRAGMA``) viennent aux étapes suivantes.

Différences couvertes :
- placeholders : SQLite ``?`` ↔ PostgreSQL ``%s`` ;
- upsert : ``INSERT OR REPLACE`` ↔ ``INSERT … ON CONFLICT DO UPDATE`` ;
- horodatage SQL : ``datetime('now')`` ↔ ``now()`` ;
- introspection de colonne : ``PRAGMA table_info`` ↔ ``information_schema``.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any


class Dialect(StrEnum):
    SQLITE = "sqlite"
    POSTGRES = "postgres"


def dialect_from_url(url: str | None) -> Dialect:
    """Déduit le dialecte d'une URL de connexion.

    Vide / ``sqlite:`` / chemin de fichier → SQLite (défaut). ``postgres``
    / ``postgresql`` → PostgreSQL.
    """
    if not url:
        return Dialect.SQLITE
    lowered = url.strip().lower()
    if lowered.startswith(("postgres://", "postgresql://", "postgresql+")):
        return Dialect.POSTGRES
    return Dialect.SQLITE


def rewrite_placeholders(sql: str, dialect: Dialect) -> str:
    """Convertit les placeholders ``?`` (qmark) vers le paramstyle du
    dialecte. No-op pour SQLite ; ``?`` → ``%s`` pour PostgreSQL.

    Les ``?`` à l'intérieur de littéraux SQL (``'...'`` / ``"..."``) ne
    sont PAS réécrits. Les ``%`` littéraux sont échappés en ``%%`` pour
    psycopg (qui interprète ``%`` dans le format).
    """
    if dialect is not Dialect.SQLITE and dialect is not Dialect.POSTGRES:
        raise ValueError(f"unsupported dialect: {dialect!r}")
    if dialect is Dialect.SQLITE:
        return sql

    out: list[str] = []
    quote: str | None = None
    for ch in sql:
        # ``%`` doit être doublé PARTOUT (psycopg le traite au niveau du
        # driver, y compris à l'intérieur des littéraux SQL comme les
        # motifs LIKE).
        if ch == "%":
            out.append("%%")
            continue
        if quote is not None:
            out.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
        elif ch == "?":
            out.append("%s")
        else:
            out.append(ch)
    return "".join(out)


def now_expr(dialect: Dialect) -> str:
    """Expression SQL de l'instant courant.

    Les colonnes horodatées de la metadata sont typées ``TEXT`` : côté
    PostgreSQL on caste donc en texte (``now()::text``) pour éviter le refus
    d'insertion d'un ``timestamptz`` dans une colonne texte.
    """
    return "now()::text" if dialect is Dialect.POSTGRES else "datetime('now')"


def upsert_sql(
    table: str,
    columns: list[str],
    *,
    conflict: list[str],
    update: list[str],
    dialect: Dialect,
) -> str:
    """Génère un INSERT idempotent (remplacement sur conflit de clé).

    - SQLite : ``INSERT OR REPLACE`` (remplace la ligne entière).
    - PostgreSQL : ``INSERT … ON CONFLICT (clés) DO UPDATE SET …``.
    """
    cols = ", ".join(columns)
    marks = ", ".join(["?"] * len(columns))
    if dialect is Dialect.SQLITE:
        return f"INSERT OR REPLACE INTO {table} ({cols}) VALUES ({marks})"  # noqa: S608
    if not conflict:
        raise ValueError("PostgreSQL upsert requires conflict columns")
    set_clause = ", ".join(f"{c} = EXCLUDED.{c}" for c in update) or ", ".join(
        f"{c} = EXCLUDED.{c}" for c in columns if c not in conflict
    )
    conflict_cols = ", ".join(conflict)
    return (
        f"INSERT INTO {table} ({cols}) VALUES ({marks}) "  # noqa: S608
        f"ON CONFLICT ({conflict_cols}) DO UPDATE SET {set_clause}"
    )


def column_exists(conn: Any, table: str, column: str, dialect: Dialect) -> bool:
    """Teste la présence d'une colonne (pour les migrations additives).

    SQLite : ``PRAGMA table_info``. PostgreSQL : ``information_schema``.
    """
    if dialect is Dialect.POSTGRES:
        # Placeholders ``?`` (style SQLite) : le backend PostgreSQL
        # (db/pg_backend) les réécrit en ``%s`` — écrire ``%s`` ici les
        # ferait doubler (``%%s``) et casserait la requête.
        row = conn.execute(
            "SELECT 1 FROM information_schema.columns WHERE table_name = ? AND column_name = ?",
            (table, column),
        ).fetchone()
        return row is not None
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    return column in cols
