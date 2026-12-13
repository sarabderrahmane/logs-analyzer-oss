"""Celery beat task : tick des exports planifiés.

Parcourt tous les ``export_schedules`` ``enabled=1`` dont
``next_run_at <= now()`` et déclenche un export job via
:func:`services.export_scheduler.tick_due_schedules`.

Activé par celery beat (cf ``celery_app.beat_schedule['exports-tick']``).
Eager mode (CELERY_TASK_ALWAYS_EAGER) : exécution sync, OK en tests.
"""

from __future__ import annotations

from typing import Any

import structlog

from logs_analyzer.tasks.celery_app import celery_app

log = structlog.get_logger()


@celery_app.task(name="logs_analyzer.export_schedules.tick", bind=True)
def tick_export_schedules(self: Any) -> dict[str, Any]:
    """Tick des schedules d'export. Retourne un résumé."""
    # Import dynamique pour ne pas charger DuckDB au démarrage du worker.
    from logs_analyzer.services.export_scheduler import tick_due_schedules

    try:
        result = tick_due_schedules()
    except Exception as exc:
        log.exception("export_schedule.tick_top_level_failed", error=str(exc))
        return {"status": "failed", "error": str(exc)}
    return {"status": "ok", **result}
