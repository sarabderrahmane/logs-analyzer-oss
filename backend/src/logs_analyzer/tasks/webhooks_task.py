"""T-B-52 — Celery task fan-out webhook avec retry exponentiel.

Pattern :

- :func:`emit_event_async` : helper sync à appeler depuis tasks/services qui
  doivent publier un event. Liste les webhooks abonnés via
  :func:`services.webhooks.list_webhooks`, dispatche un task Celery par
  webhook (retry isolé par destination — sinon une seule URL flaky bloque
  toutes les autres). Génère un ``event_id`` partagé entre tous les webhooks
  pour permettre la corrélation côté observabilité.

- :func:`deliver_webhook` : Celery task qui délivre un event à **un seul**
  webhook avec retry exponential (60s / 300s / 1800s, jitter). Idempotency
  via ``event_id`` stable d'un retry à l'autre (header
  ``X-Logs-Analyzer-Event-Id`` côté receiver). Les statuts terminaux non
  retryables (``disabled``, ``not-subscribed``, ``ssrf-blocked``,
  ``webhook_deleted``) court-circuitent le retry.

Eager mode (``CELERY_TASK_ALWAYS_EAGER=true``) : tout est sync — les tests
n'ont pas besoin de broker, l'émission depuis ``ingest_task`` ou ``run_engine``
provoque immédiatement le POST httpx (mocké dans les tests dédiés).
"""

from __future__ import annotations

import uuid as uuidlib
from typing import Any

import structlog

from logs_analyzer.tasks.celery_app import celery_app

log = structlog.get_logger()


# Statuts retournés par ``deliver_to_webhook`` qu'on ne veut PAS retry :
# ce sont des décisions logiques (webhook désactivé, pas abonné, URL SSRF
# refusée par la blocklist) et non des échecs transitoires. Retry serait
# inutile et amplifierait les logs.
_TERMINAL_ERRORS = frozenset({"disabled", "not-subscribed", "ssrf-blocked"})


@celery_app.task(
    name="logs_analyzer.webhooks.deliver",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=60,
    retry_backoff_max=1800,
    retry_jitter=True,
    max_retries=3,
)
def deliver_webhook(
    self: Any,
    webhook_id: str,
    event: str,
    payload: dict[str, Any],
    event_id: str,
) -> dict[str, Any]:
    """Délivre un event à un webhook unique. Retry Celery sur erreur HTTP/réseau."""
    from logs_analyzer.services.webhooks import deliver_to_webhook, get_webhook

    wh = get_webhook(webhook_id)
    if wh is None:
        log.info(
            "webhooks.deliver_skipped_deleted",
            webhook_id=webhook_id,
            event=event,
        )
        return {"status": "skipped", "reason": "webhook_deleted"}

    code, err = deliver_to_webhook(
        wh,
        event=event,
        payload=payload,
        event_id=event_id,
    )
    if err is None or err in _TERMINAL_ERRORS:
        return {"status_code": code, "error": err}

    log.warning(
        "webhooks.deliver_failed",
        webhook_id=webhook_id,
        event=event,
        error=err,
    )
    # autoretry_for=(Exception,) → Celery va retry.
    raise RuntimeError(f"webhook delivery failed: {err}")


def emit_event_async(
    *,
    project_id: str,
    event: str,
    payload: dict[str, Any],
) -> int:
    """Fan-out async : un task Celery par webhook abonné. Retourne le nombre
    de tasks dispatchés.

    Les webhooks désactivés ou non abonnés à ``event`` sont filtrés ici
    avant le dispatch, pour éviter de payer un round-trip broker pour
    une décision logique immédiate. Un même ``event_id`` est partagé par
    tous les destinataires : pratique pour corréler côté observabilité
    et — couplé au header — pour dédupliquer un receiver qui voit deux
    URLs pointer dessus.
    """
    from logs_analyzer.services.webhooks import (
        SUPPORTED_EVENTS,
        list_webhooks,
    )

    if event not in SUPPORTED_EVENTS:
        raise ValueError(f"unsupported event: {event}")

    eid = str(uuidlib.uuid4())
    dispatched = 0
    for wh in list_webhooks(project_id):
        if not wh.enabled:
            continue
        if wh.event_set and event not in wh.event_set:
            continue
        deliver_webhook.delay(
            webhook_id=wh.id,
            event=event,
            payload=payload,
            event_id=eid,
        )
        dispatched += 1
    return dispatched
