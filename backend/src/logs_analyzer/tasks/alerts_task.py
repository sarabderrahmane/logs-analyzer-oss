"""Celery tasks : tick d'évaluation des alertes + delivery async.

- ``tick_alerts`` : récupère toutes les règles ``enabled`` et appelle
  ``evaluate_and_fire(rule, async_delivery=True)``. La livraison
  webhook réelle est déléguée à ``deliver_alert`` pour ne pas bloquer
  le tick sur N règles (10s timeout × N peut dépasser la fenêtre beat
  de 5min).
- ``deliver_alert`` : effectue le POST httpx vers le webhook et patche
  ``delivery_status`` sur le trigger row. Retry géré par Celery
  (3 essais, exponential backoff 60s/300s/1800s).

Eager mode (CELERY_TASK_ALWAYS_EAGER=true) : tout est sync — comportement
identique au mode legacy pré-async.
"""

from __future__ import annotations

from typing import Any

import structlog

from logs_analyzer.tasks.celery_app import celery_app

log = structlog.get_logger()


@celery_app.task(name="logs_analyzer.alerts.tick", bind=True)
def tick_alerts(self: Any) -> dict[str, Any]:
    """Évalue toutes les règles activées. Retourne un résumé.

    Utilise ``async_delivery=True`` : le tick n'attend pas la fin du POST
    webhook avant d'évaluer la règle suivante. La latence du tick devient
    O(N_rules × eval_time), et non plus O(N_rules × 10s_timeout).
    """
    # Import dynamique pour éviter de tirer DuckDB au démarrage du worker.
    from logs_analyzer.services.alerts import evaluate_and_fire, list_rules

    rules = list_rules(enabled_only=True)
    fired = 0
    evaluated = 0
    errors = 0
    for rule in rules:
        evaluated += 1
        try:
            _result, trigger = evaluate_and_fire(rule, async_delivery=True)
            if trigger is not None:
                fired += 1
        except Exception as exc:
            errors += 1
            log.exception("alerts.tick_eval_failed", rule_id=rule.id, error=str(exc))
    log.info(
        "alerts.tick_done",
        evaluated=evaluated,
        fired=fired,
        errors=errors,
    )
    return {
        "evaluated": evaluated,
        "fired": fired,
        "errors": errors,
    }


@celery_app.task(
    name="logs_analyzer.alerts.deliver",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=60,
    retry_backoff_max=1800,
    retry_jitter=True,
    max_retries=3,
)
def deliver_alert(
    self: Any,
    rule_id: str,
    trigger_id: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Effectue la livraison webhook d'un trigger d'alerte.

    Délégué depuis ``evaluate_and_fire(async_delivery=True)``. Retry
    Celery exponential (60s/300s/1800s, jitter). Le ``delivery_status``
    final est patché sur le trigger row via
    ``services.alerts.update_trigger_delivery``.
    """
    from logs_analyzer.services.alerts import (
        _deliver,
        get_rule,
        update_trigger_delivery,
    )

    rule = get_rule(rule_id)
    if rule is None:
        log.warning("alerts.deliver_rule_gone", rule_id=rule_id, trigger_id=trigger_id)
        update_trigger_delivery(trigger_id, delivery_status="failed:rule_deleted")
        return {"status": "skipped", "reason": "rule_deleted"}

    # ``trigger_id`` sert d'event-id stable : les retries Celery
    # passent le même id, le receiver peut déduper.
    status = _deliver(rule, payload, event_id=trigger_id)
    update_trigger_delivery(trigger_id, delivery_status=status)
    # Si delivery a échoué côté HTTP (5xx, timeout), on laisse Celery
    # retry — on raise pour déclencher autoretry_for.
    if status.startswith("failed:"):
        log.warning(
            "alerts.deliver_failed",
            rule_id=rule_id,
            trigger_id=trigger_id,
            status=status,
        )
        # Note: autoretry_for=(Exception,) → on raise pour retry.
        raise RuntimeError(f"webhook delivery failed: {status}")
    return {"status": status, "rule_id": rule_id, "trigger_id": trigger_id}
