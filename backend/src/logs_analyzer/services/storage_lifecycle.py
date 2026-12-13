"""T-B-56 — Cycle de vie DuckDB : archivage Parquet froid + compaction.

Sans gestion explicite, une session ingérée en continu finit par avoir
une DB hot de plusieurs Go et des queries de plus en plus lentes. Ce
module permet de :

1. **Archiver** les hits ``ts < now() - retention_hot_days`` en parquet
   sous ``cold/{session_id}/{yyyy-mm}.parquet`` (un fichier par mois),
   puis de les SUPPRIMER de ``log_hits``. La partition mensuelle facilite
   ensuite l'expiration ``retention_cold_days``.
2. **Compacter** la DB hot via ``VACUUM ANALYZE`` (libère l'espace
   physique des lignes supprimées et rafraîchit les stats de planner).
3. **Lire** transparently l'union ``hot ∪ cold`` via une view temporaire
   ``log_hits_all`` créée à la demande — les aggregators standards ne
   sont PAS modifiés (ils continuent à lire ``log_hits`` = hot only) ;
   les callers qui ont besoin de la fenêtre historique complète passent
   par :func:`query_session_all_hits`.

Pourquoi pas une VUE permanente ``log_hits``→union ? DuckDB refuse une
``CREATE VIEW`` qui pointe sur un ``read_parquet`` d'un path inexistant,
et le set de parquets change avec chaque tick lifecycle. Une view
temporaire créée à la demande évite les invalidations en chaîne.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import structlog

from logs_analyzer.config import (
    cold_storage_dir,
    get_settings,
    session_db_path,
)
from logs_analyzer.storage import session_db_connection

log = structlog.get_logger()


# Colonnes exactes de ``log_hits`` (cf migration 0001 + 0002 + 0005 + 0010).
# On les liste explicitement pour que les parquets aient un schéma stable,
# indépendamment de l'ordre que DuckDB renvoie via ``SELECT *``.
_HIT_COLUMNS: tuple[str, ...] = (
    "ts",
    "date",
    "hour",
    "method",
    "url_path",
    "url_query",
    "url_full_hash",
    "status",
    "bytes_sent",
    "response_time_ms",
    "client_ip",
    "user_agent",
    "referer",
    "bot_family",
    "bot_subtype",
    "bot_verified",
    "bot_spoofed",
    "bot_verification",
    "bot_verification_reason",
    "bot_verification_source",
    "bot_verified_at",
    "page_template",
    "page_indexable",
    "page_canonical_self",
    "page_depth",
    "hit_signature",
    "host",
)


def _list_cold_parquets(session_id: str) -> list[Path]:
    cold = cold_storage_dir(session_id)
    return sorted(p for p in cold.glob("*.parquet") if p.is_file())


def _cutoff_iso(hot_days: int) -> str:
    """Cutoff ISO8601 en UTC — DuckDB compare bien sur TIMESTAMP."""
    return (datetime.now(UTC) - timedelta(days=hot_days)).strftime("%Y-%m-%d %H:%M:%S")


def archive_session_hits(
    session_id: str,
    *,
    hot_days: int | None = None,
) -> dict[str, Any]:
    """Archive les hits ``ts < cutoff`` en parquet et les supprime de la DB hot.

    Stratégie :
    - 1 fichier par mois (``yyyy-mm.parquet``). Si le fichier existe déjà
      pour ce mois (re-run du tick ou archive overlap), on UNION avec le
      contenu courant et on réécrit atomiquement (rename .tmp → .parquet).
    - On copie d'abord, on supprime ensuite (atomic-ish : crash entre les
      deux laisse des données dupliquées hot+cold, ce qui est moins pire
      que de perdre les hits archivés).

    Retourne ``{archived_rows, months, hot_remaining, cutoff}``.
    """
    settings = get_settings()
    hot_days = hot_days if hot_days is not None else settings.retention_hot_days
    cutoff = _cutoff_iso(hot_days)
    cold_dir = cold_storage_dir(session_id)

    archived_rows = 0
    months: list[str] = []

    with session_db_connection(session_id) as conn:
        # 1) Identifier les mois affectés par le cutoff
        month_rows = conn.execute(
            """
            SELECT strftime(ts, '%Y-%m') AS yyyymm, COUNT(*) AS n
            FROM log_hits
            WHERE ts < ?::TIMESTAMP
            GROUP BY yyyymm
            ORDER BY yyyymm
            """,
            (cutoff,),
        ).fetchall()

        if not month_rows:
            hot_total_row = conn.execute("SELECT COUNT(*) FROM log_hits").fetchone()
            return {
                "archived_rows": 0,
                "months": [],
                "hot_remaining": int(hot_total_row[0] if hot_total_row else 0),
                "cutoff": cutoff,
            }

        # 2) Pour chaque mois, export → parquet temporaire → swap atomique
        for yyyymm, n in month_rows:
            target = cold_dir / f"{yyyymm}.parquet"
            tmp = cold_dir / f".{yyyymm}.tmp.parquet"
            cols_csv = ", ".join(_HIT_COLUMNS)

            # DuckDB refuse les statements préparés (``?``) sitôt qu'on
            # mélange ``read_parquet`` ou ``COPY ... TO`` ; on inline donc
            # les valeurs après validation stricte. ``yyyymm`` vient de
            # ``strftime(ts, '%Y-%m')`` côté SQL → toujours 7 chars
            # ``yyyy-mm``. ``cutoff`` est généré par
            # :func:`_cutoff_iso` (ISO ASCII). Aucun input utilisateur,
            # mais on garde un quote escape par défense en profondeur.
            yyyymm_lit = yyyymm.replace("'", "''")
            cutoff_lit = cutoff.replace("'", "''")

            if target.exists():
                tmp_view = f"_archive_merge_{yyyymm.replace('-', '_')}"
                target_lit = target.as_posix().replace("'", "''")
                conn.execute(
                    f"""
                    CREATE OR REPLACE TEMPORARY VIEW {tmp_view} AS
                    SELECT {cols_csv} FROM read_parquet('{target_lit}')
                    UNION ALL
                    SELECT {cols_csv} FROM log_hits
                    WHERE strftime(ts, '%Y-%m') = '{yyyymm_lit}'
                      AND ts < TIMESTAMP '{cutoff_lit}'
                    """  # noqa: S608
                )
                conn.execute(
                    f"COPY (SELECT {cols_csv} FROM {tmp_view}) "  # noqa: S608
                    f"TO '{tmp.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)"
                )
                conn.execute(f"DROP VIEW {tmp_view}")
            else:
                conn.execute(
                    f"""
                    COPY (
                        SELECT {cols_csv} FROM log_hits
                        WHERE strftime(ts, '%Y-%m') = '{yyyymm_lit}'
                          AND ts < TIMESTAMP '{cutoff_lit}'
                    ) TO '{tmp.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)
                    """  # noqa: S608
                )

            # Rename atomique tmp → target (POSIX & Windows).
            tmp.replace(target)

            archived_rows += int(n)
            months.append(yyyymm)

        # 3) Suppression des hits archivés. On filtre sur la même cutoff
        #    pour éviter les races avec un ingest qui aurait posé des hits
        #    fraîchement vieillis entre les étapes 1 et 3.
        conn.execute(
            "DELETE FROM log_hits WHERE ts < ?::TIMESTAMP",
            (cutoff,),
        )

        hot_total_row = conn.execute("SELECT COUNT(*) FROM log_hits").fetchone()
        hot_remaining = int(hot_total_row[0] if hot_total_row else 0)

    log.info(
        "lifecycle.archive_done",
        session_id=session_id,
        archived_rows=archived_rows,
        months=months,
        hot_remaining=hot_remaining,
        cutoff=cutoff,
    )
    return {
        "archived_rows": archived_rows,
        "months": months,
        "hot_remaining": hot_remaining,
        "cutoff": cutoff,
    }


def compact_session(session_id: str) -> dict[str, Any]:
    """``VACUUM ANALYZE`` sur la DB hot. Retourne ``{db_bytes_before,
    db_bytes_after, duration_ms}`` pour observabilité.

    DuckDB libère l'espace des lignes supprimées et reconstruit les stats
    de planner. Sans ça, le fichier .duckdb continue de grossir même
    après un DELETE massif.
    """
    db_path = session_db_path(session_id)
    before = db_path.stat().st_size if db_path.exists() else 0
    started = time.monotonic()
    with session_db_connection(session_id) as conn:
        # VACUUM seul sur DuckDB ; ANALYZE est implicite à chaque CHECKPOINT.
        # On force un CHECKPOINT pour qu'un WAL pending ne masque pas le gain.
        conn.execute("CHECKPOINT")
        conn.execute("VACUUM")
        conn.execute("ANALYZE")
    after = db_path.stat().st_size if db_path.exists() else 0
    duration_ms = int((time.monotonic() - started) * 1000)
    log.info(
        "lifecycle.compact_done",
        session_id=session_id,
        db_bytes_before=before,
        db_bytes_after=after,
        bytes_reclaimed=max(0, before - after),
        duration_ms=duration_ms,
    )
    return {
        "db_bytes_before": before,
        "db_bytes_after": after,
        "duration_ms": duration_ms,
    }


def purge_old_cold_parquets(
    session_id: str,
    *,
    cold_days: int | None = None,
) -> dict[str, Any]:
    """Supprime les parquets dont le mois est antérieur à ``cold_days``.

    Si ``cold_days`` <= 0 (default settings), aucune purge — le froid
    s'accumule indéfiniment, à charge du déployeur de définir un seuil
    aligné sur ses obligations RGPD.
    """
    settings = get_settings()
    cold_days = cold_days if cold_days is not None else settings.retention_cold_days
    if cold_days <= 0:
        return {"deleted": 0, "kept": len(_list_cold_parquets(session_id))}

    cutoff_dt = datetime.now(UTC) - timedelta(days=cold_days)
    deleted: list[str] = []
    kept = 0
    for parquet in _list_cold_parquets(session_id):
        try:
            # Stem = "yyyy-mm" → parse pour comparer au cutoff.
            year_s, month_s = parquet.stem.split("-")
            file_month = datetime(int(year_s), int(month_s), 1, tzinfo=UTC)
        except (ValueError, IndexError):
            kept += 1
            continue
        if file_month < cutoff_dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0):
            try:
                parquet.unlink()
                deleted.append(parquet.name)
            except OSError as exc:
                log.warning(
                    "lifecycle.purge_cold_failed",
                    session_id=session_id,
                    parquet=str(parquet),
                    error=str(exc),
                )
                kept += 1
        else:
            kept += 1
    if deleted:
        log.info(
            "lifecycle.purge_cold_done",
            session_id=session_id,
            deleted=deleted,
            kept=kept,
            cold_days=cold_days,
        )
    return {"deleted": len(deleted), "kept": kept}


def run_full_lifecycle(
    session_id: str,
    *,
    hot_days: int | None = None,
    cold_days: int | None = None,
) -> dict[str, Any]:
    """Pipeline complet : archive → purge cold → compact. Retourne le résumé
    agrégé. Utilisé par :func:`tasks.lifecycle_task.lifecycle_tick`."""
    archive = archive_session_hits(session_id, hot_days=hot_days)
    purge = purge_old_cold_parquets(session_id, cold_days=cold_days)
    compact = compact_session(session_id) if archive["archived_rows"] > 0 else None
    return {
        "archive": archive,
        "purge": purge,
        "compact": compact,
    }


# ---------------------------------------------------------------------------
# Read path : hot ∪ cold
# ---------------------------------------------------------------------------


def query_session_all_hits(
    session_id: str,
    sql: str,
    params: tuple[Any, ...] = (),
) -> list[tuple[Any, ...]]:
    """Exécute ``sql`` sur l'union ``log_hits ∪ parquets froids``.

    ``sql`` doit référencer la table virtuelle ``log_hits_all`` (et NON
    ``log_hits``). On crée la view temporaire à la connexion puis on
    exécute la query — pas de view permanente côté schéma, ce qui évite
    les invalidations à chaque tick lifecycle.

    Aggregators existants qui interrogent ``log_hits`` directement
    continuent de voir uniquement le hot. C'est intentionnel : ce helper
    est dédié aux queries explicitement historiques.
    """
    cold = _list_cold_parquets(session_id)
    cols_csv = ", ".join(_HIT_COLUMNS)
    with session_db_connection(session_id, read_only=True) as conn:
        if cold:
            paths_array = "[" + ", ".join(f"'{p.as_posix()}'" for p in cold) + "]"
            conn.execute(
                f"""
                CREATE OR REPLACE TEMPORARY VIEW log_hits_all AS
                SELECT {cols_csv} FROM log_hits
                UNION ALL
                SELECT {cols_csv} FROM read_parquet({paths_array})
                """  # noqa: S608
            )
        else:
            conn.execute(
                f"""
                CREATE OR REPLACE TEMPORARY VIEW log_hits_all AS
                SELECT {cols_csv} FROM log_hits
                """  # noqa: S608
            )
        rows: list[tuple[Any, ...]] = conn.execute(sql, params).fetchall()
        return rows


def cold_parquets_info(session_id: str) -> dict[str, Any]:
    """Métadonnées des parquets froids d'une session (pour /info ou debug)."""
    files = _list_cold_parquets(session_id)
    total_bytes = sum(p.stat().st_size for p in files)
    return {
        "count": len(files),
        "total_bytes": total_bytes,
        "files": [{"name": p.name, "bytes": p.stat().st_size} for p in files],
    }
