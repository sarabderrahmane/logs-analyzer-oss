"""T-B-10 — Configuration Celery centrale.

Le worker se lance avec :
    celery -A logs_analyzer.tasks.celery_app worker --loglevel=info --pool=solo

Le pool solo simplifie le développement Windows. Sur Linux prod, on
passera à `prefork` avec concurrency=2-4.

Mode eager (`CELERY_TASK_ALWAYS_EAGER=true`) : exécute les tasks dans
le process appelant. Utilisé en tests pour ne pas dépendre de Redis,
et en mode dev sans broker.
"""

from __future__ import annotations

from celery import Celery

from logs_analyzer.config import get_settings


def make_celery() -> Celery:
    settings = get_settings()
    app = Celery(
        "logs_analyzer",
        broker=settings.celery_broker_url,
        backend=settings.celery_result_backend,
        include=[
            "logs_analyzer.tasks.ingest_task",
            "logs_analyzer.tasks.export_task",
            "logs_analyzer.tasks.alerts_task",
            "logs_analyzer.tasks.export_scheduler_task",
            "logs_analyzer.tasks.auth_task",
            "logs_analyzer.tasks.lifecycle_task",
            "logs_analyzer.tasks.ingest_remote_task",
        ],
    )
    app.conf.update(
        task_always_eager=settings.celery_task_always_eager,
        task_eager_propagates=settings.celery_task_always_eager,
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        # Hard limit 30 min par task (soft 25 min).
        task_time_limit=30 * 60,
        task_soft_time_limit=25 * 60,
        # Retry défauts raisonnables ; chaque task peut surcharger
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        # Phase F — celery beat schedule pour le tick d'alertes (5 min).
        # Activé seulement quand le user lance `celery beat -A ...`.
        beat_schedule={
            "alerts-tick": {
                "task": "logs_analyzer.alerts.tick",
                "schedule": 300.0,
            },
            # Tick toutes les 5 min également : la granularité min utile
            # pour les exports planifiés (cron */5).
            "export-schedules-tick": {
                "task": "logs_analyzer.export_schedules.tick",
                "schedule": 300.0,
            },
            # T-B-50 — cleanup des refresh tokens expirés une fois par
            # jour. La table grossit à chaque login/rotation ; un row
            # expiré n'est pas exploitable (le JWT ``exp`` le bloque) mais
            # on garde la table compacte.
            "auth-purge-refresh-tokens": {
                "task": "logs_analyzer.auth.purge_refresh_tokens",
                "schedule": 86400.0,
            },
            # T-B-56 — tick quotidien lifecycle DuckDB (archive parquet +
            # VACUUM). No-op si ``Settings.lifecycle_enabled = False``.
            "lifecycle-tick": {
                "task": "logs_analyzer.lifecycle.tick",
                "schedule": 86400.0,
            },
        },
    )
    return app


celery_app = make_celery()

# Phase 4.6 — instrumentation OpenTelemetry des tâches (no-op si
# otel_enabled=False ou libs absentes).
from logs_analyzer.observability.otel import instrument_celery  # noqa: E402

instrument_celery()
