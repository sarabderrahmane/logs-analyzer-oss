"""T-B-56 — Celery beat tick : lifecycle DuckDB pour toutes les sessions.

Tick quotidien (configuré dans ``celery_app.beat_schedule``) qui itère
les sessions ``processed`` et appelle :func:`run_full_lifecycle` sur
chacune. Inactif si ``Settings.lifecycle_enabled = False`` (default) :
on retourne ``{skipped: "disabled"}`` pour rester observable sans rien
toucher.

Une exception dans une session ne bloque pas les suivantes — chaque
session est try/except'ée individuellement et son erreur logguée.
"""

from __future__ import annotations

from typing import Any

import structlog

from logs_analyzer.tasks.celery_app import celery_app

log = structlog.get_logger()


@celery_app.task(name="logs_analyzer.lifecycle.tick", bind=True)
def lifecycle_tick(self: Any) -> dict[str, Any]:
    """Itère les sessions et applique le pipeline lifecycle. Retourne un résumé."""
    from logs_analyzer import metadata
    from logs_analyzer.config import get_settings
    from logs_analyzer.services.storage_lifecycle import run_full_lifecycle

    settings = get_settings()
    if not settings.lifecycle_enabled:
        log.info("lifecycle.tick_disabled")
        return {"skipped": "disabled"}

    # Audit P0.4 — tant que les agrégateurs ne lisent pas hot+cold, les
    # hits archivés deviennent invisibles pour dashboards/KPI/alertes.
    # On loggue ce warning à chaque tick pour que l'activation reste un
    # choix conscient et traçable, pas un oubli de config.
    log.warning(
        "lifecycle.analytics_blindspot",
        detail=(
            "lifecycle_enabled=true : les hits archivés en parquet ne sont "
            "plus visibles des agrégateurs (hot-only). Cf audit P0.4."
        ),
    )

    sessions = metadata.list_sessions(limit=10_000, offset=0)
    processed_sessions = [s for s in sessions if s.status == "processed"]
    summary = {
        "scanned": len(processed_sessions),
        "archived_rows_total": 0,
        "bytes_reclaimed_total": 0,
        "errors": 0,
    }
    for sess in processed_sessions:
        try:
            res = run_full_lifecycle(
                sess.id,
                hot_days=settings.retention_hot_days,
                cold_days=settings.retention_cold_days,
            )
            summary["archived_rows_total"] += int(res["archive"].get("archived_rows") or 0)
            if res["compact"]:
                before = int(res["compact"].get("db_bytes_before") or 0)
                after = int(res["compact"].get("db_bytes_after") or 0)
                summary["bytes_reclaimed_total"] += max(0, before - after)
        except Exception as exc:
            summary["errors"] += 1
            log.exception(
                "lifecycle.tick_session_failed",
                session_id=sess.id,
                error=str(exc),
            )
    log.info("lifecycle.tick_done", **summary)
    return summary
