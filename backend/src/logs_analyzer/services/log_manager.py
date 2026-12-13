"""Log Manager — qualité de l'ingestion de logs (Phase D).

Fonctions :

- :func:`record_ingest_file_start` : crée un row ``ingest_files`` au début
  d'un ingest (status=``processing``).
- :func:`record_parse_error` : insère un échantillon d'erreur dans
  ``ingest_parse_errors`` (cap configurable).
- :func:`finalize_ingest_file` : met à jour le row avec les compteurs +
  status final (``processed`` / ``failed``).
- :func:`list_ingest_files` : pour la page Log Manager.
- :func:`list_parse_errors` : drill-down d'un fichier.

Toutes les fonctions opèrent sur la session DuckDB (cf. migration 0007).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import structlog

from logs_analyzer.parsers import LogParseError
from logs_analyzer.storage import init_db, query_dict, session_db_connection

log = structlog.get_logger()


DEFAULT_ERROR_SAMPLE_CAP = 200


# ---------------------------------------------------------------------------
# Insert helpers
# ---------------------------------------------------------------------------


def record_ingest_file_start(
    session_id: str,
    *,
    file_name: str,
    file_path: str | None,
    job_id: str | None,
    mode: str,
) -> str:
    """Crée un ``ingest_files`` row avec status=processing. Retourne ``id``."""
    init_db(session_id)
    file_id = str(uuid.uuid4())
    size_bytes: int | None = None
    if file_path:
        try:
            size_bytes = Path(file_path).stat().st_size
        except OSError:
            size_bytes = None
    with session_db_connection(session_id) as conn:
        conn.execute(
            """
            INSERT INTO ingest_files (
                id, job_id, file_name, file_path, size_bytes,
                ingested_at, status, mode
            ) VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, 'processing', ?)
            """,
            (file_id, job_id, file_name, file_path, size_bytes, mode),
        )
    return file_id


def record_parse_error(
    session_id: str,
    *,
    ingest_file_id: str,
    error: LogParseError,
) -> None:
    """Insère une erreur de parsing échantillon. ``raw_line`` est tronqué à 500 char."""
    with session_db_connection(session_id) as conn:
        conn.execute(
            """
            INSERT INTO ingest_parse_errors (
                ingest_file_id, line_number, raw_line, reason, recorded_at
            ) VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            """,
            (
                ingest_file_id,
                int(error.line_number),
                (error.raw_line or "")[:500],
                error.reason[:200],
            ),
        )


def finalize_ingest_file(
    session_id: str,
    ingest_file_id: str,
    *,
    status: str,
    detected_format: str | None = None,
    timezone_assumed: str | None = None,
    total_lines: int = 0,
    parsed_hits: int = 0,
    rejected_lines: int = 0,
    bot_hits: int = 0,
    seo_visit_hits: int = 0,
    duration_ms: int | None = None,
    window_start: datetime | None = None,
    window_end: datetime | None = None,
    error: str | None = None,
) -> None:
    """Met à jour le row avec les compteurs et statut final."""
    with session_db_connection(session_id) as conn:
        conn.execute(
            """
            UPDATE ingest_files SET
                status            = ?,
                detected_format   = COALESCE(?, detected_format),
                timezone_assumed  = COALESCE(?, timezone_assumed),
                total_lines       = ?,
                parsed_hits       = ?,
                rejected_lines    = ?,
                bot_hits          = ?,
                seo_visit_hits    = ?,
                duration_ms       = ?,
                window_start      = ?,
                window_end        = ?,
                error             = ?
            WHERE id = ?
            """,
            (
                status,
                detected_format,
                timezone_assumed,
                int(total_lines),
                int(parsed_hits),
                int(rejected_lines),
                int(bot_hits),
                int(seo_visit_hits),
                duration_ms,
                window_start,
                window_end,
                error[:1000] if error else None,
                ingest_file_id,
            ),
        )


# ---------------------------------------------------------------------------
# Read helpers
# ---------------------------------------------------------------------------


def list_ingest_files(session_id: str) -> list[dict[str, Any]]:
    """Liste tous les ingest files de la session, plus récent en premier."""
    if not _table_exists(session_id, "ingest_files"):
        return []
    rows = query_dict(
        session_id,
        """
        SELECT
            id, job_id, file_name, file_path, size_bytes,
            ingested_at, duration_ms, status, error,
            detected_format, timezone_assumed,
            total_lines, parsed_hits, rejected_lines,
            window_start, window_end,
            bot_hits, seo_visit_hits, mode
        FROM ingest_files
        ORDER BY ingested_at DESC
        """,
    )
    out: list[dict[str, Any]] = []
    for r in rows:
        rec = dict(r)
        if rec.get("id") is not None:
            rec["id"] = str(rec["id"])
        if rec.get("ingested_at") is not None:
            rec["ingested_at"] = rec["ingested_at"].isoformat()
        if rec.get("window_start") is not None:
            rec["window_start"] = rec["window_start"].isoformat()
        if rec.get("window_end") is not None:
            rec["window_end"] = rec["window_end"].isoformat()
        total = int(rec.get("total_lines") or 0)
        rejected = int(rec.get("rejected_lines") or 0)
        rec["error_rate"] = round(rejected / total, 4) if total > 0 else 0.0
        out.append(rec)
    return out


def list_parse_errors(
    session_id: str,
    *,
    ingest_file_id: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    if not _table_exists(session_id, "ingest_parse_errors"):
        return []
    if ingest_file_id:
        rows = query_dict(
            session_id,
            """
            SELECT ingest_file_id, line_number, raw_line, reason, recorded_at
            FROM ingest_parse_errors
            WHERE ingest_file_id = ?
            ORDER BY line_number ASC
            LIMIT ?
            """,
            (ingest_file_id, int(limit)),
        )
    else:
        rows = query_dict(
            session_id,
            """
            SELECT ingest_file_id, line_number, raw_line, reason, recorded_at
            FROM ingest_parse_errors
            ORDER BY recorded_at DESC
            LIMIT ?
            """,
            (int(limit),),
        )
    for r in rows:
        if r.get("ingest_file_id") is not None:
            r["ingest_file_id"] = str(r["ingest_file_id"])
        if r.get("recorded_at") is not None:
            r["recorded_at"] = r["recorded_at"].isoformat()
    return rows


def _table_exists(session_id: str, table_name: str) -> bool:
    """Retourne True si la table DuckDB existe pour la session."""
    from logs_analyzer.storage import db_exists

    if not db_exists(session_id):
        return False
    with session_db_connection(session_id, read_only=True) as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = ?",
            (table_name,),
        ).fetchone()
    return bool(row and row[0])
