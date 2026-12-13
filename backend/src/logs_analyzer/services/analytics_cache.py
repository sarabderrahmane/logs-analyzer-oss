"""Materialized analytics cache for expensive dashboard payloads."""

from __future__ import annotations

import json
from typing import Any

import structlog

from logs_analyzer.storage import db_exists, session_db_connection

log = structlog.get_logger()

DASHBOARD_SUMMARY_KEY = "dashboard_summary:v1:googlebot:25"


def get_dashboard_summary(session_id: str) -> dict[str, Any] | None:
    if not db_exists(session_id):
        return None
    try:
        with session_db_connection(session_id, read_only=True) as conn:
            row = conn.execute(
                """
                SELECT payload_json
                FROM analytics_cache
                WHERE cache_key = ?
                """,
                (DASHBOARD_SUMMARY_KEY,),
            ).fetchone()
    except Exception as exc:
        log.debug("analytics_cache.read_failed", session_id=session_id, error=str(exc))
        return None
    if not row:
        return None
    try:
        payload = json.loads(str(row[0]))
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def set_dashboard_summary(session_id: str, payload: dict[str, Any]) -> None:
    with session_db_connection(session_id) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO analytics_cache
                (cache_key, payload_json, computed_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            """,
            (DASHBOARD_SUMMARY_KEY, json.dumps(payload, separators=(",", ":"))),
        )


def refresh_dashboard_summary(session_id: str) -> dict[str, Any]:
    from logs_analyzer import aggregator

    payload = aggregator.dashboard_summary(session_id)
    set_dashboard_summary(session_id, payload)
    return payload
