"""T-B-52 — Webhooks sortants (Slack/Teams/HTTP) avec HMAC + SSRF guard.

Service standalone responsable de :
- Persister les webhooks (table ``webhooks`` migration 0006).
- Émettre les événements avec retry exponential (1m / 5m / 30m, 3 tries).
- Signer en HMAC-SHA256 (header ``X-Logs-Analyzer-Signature``).
- Refuser les URLs internes (SSRF blocklist : 127.0.0.0/8, 10.0.0.0/8,
  172.16.0.0/12, 192.168.0.0/16, 169.254.0.0/16).

Événements pris en charge :
- ``ingest.completed``  — payload : session_id, hits, status
- ``insight.created``   — payload : insight_id, pattern, severity
- ``alert.fired``       — payload : alert_id, name, threshold, value

Le module ne dépend pas de FastAPI. Il est appelé soit directement
(ex. depuis une task Celery), soit via le router ``api/webhooks.py``.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
import uuid as uuidlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
import structlog

from logs_analyzer.services.url_safety import is_url_blocked
from logs_analyzer.sqlite_util import connect_metadata

log = structlog.get_logger()


SUPPORTED_EVENTS = frozenset(
    {
        "ingest.completed",
        "insight.created",
        "alert.fired",
        # T-B-53 — émis quand une règle qui était en ``firing`` repasse
        # sous le seuil (transition firing -> ok). Permet aux receivers
        # de fermer leurs incidents au lieu d'attendre un timeout.
        "alert.resolved",
    }
)


@dataclass
class Webhook:
    id: str
    project_id: str
    kind: str
    url: str
    secret: str | None
    events: str  # CSV
    enabled: bool
    last_delivered_at: str | None
    last_status_code: int | None
    last_error: str | None
    created_at: str
    updated_at: str

    @property
    def event_set(self) -> set[str]:
        return {e.strip() for e in self.events.split(",") if e.strip()}


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def _conn() -> Iterator[sqlite3.Connection]:
    conn = connect_metadata()
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def sign_payload(secret: str, body: bytes) -> str:
    """HMAC-SHA256 hex digest."""
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def create_webhook(
    *,
    project_id: str,
    url: str,
    kind: str = "http",
    secret: str | None = None,
    events: list[str] | None = None,
) -> Webhook:
    if events is None:
        events = []
    bad = [e for e in events if e not in SUPPORTED_EVENTS]
    if bad:
        raise ValueError(f"unsupported events: {bad}")
    if is_url_blocked(url):
        raise ValueError(f"url refused (SSRF guard): {url}")
    if kind not in ("slack", "teams", "http"):
        raise ValueError(f"invalid kind: {kind}")
    wid = str(uuidlib.uuid4())
    now = _now()
    with _conn() as c:
        c.execute(
            "INSERT INTO webhooks (id, project_id, kind, url, secret, events, "
            "enabled, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)",
            (wid, project_id, kind, url, secret, ",".join(events), now, now),
        )
    return Webhook(
        id=wid,
        project_id=project_id,
        kind=kind,
        url=url,
        secret=secret,
        events=",".join(events),
        enabled=True,
        last_delivered_at=None,
        last_status_code=None,
        last_error=None,
        created_at=now,
        updated_at=now,
    )


def list_webhooks(project_id: str) -> list[Webhook]:
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM webhooks WHERE project_id = ? ORDER BY created_at DESC",
            (project_id,),
        ).fetchall()
    return [_row_to_webhook(r) for r in rows]


def get_webhook(webhook_id: str) -> Webhook | None:
    with _conn() as c:
        row = c.execute("SELECT * FROM webhooks WHERE id = ?", (webhook_id,)).fetchone()
    return _row_to_webhook(row) if row else None


def delete_webhook(webhook_id: str) -> bool:
    with _conn() as c:
        cur = c.execute("DELETE FROM webhooks WHERE id = ?", (webhook_id,))
    return cur.rowcount > 0


def update_delivery(
    webhook_id: str,
    *,
    status_code: int | None,
    error: str | None,
) -> None:
    with _conn() as c:
        c.execute(
            "UPDATE webhooks SET last_delivered_at = ?, last_status_code = ?, "
            "last_error = ?, updated_at = ? WHERE id = ?",
            (_now(), status_code, error, _now(), webhook_id),
        )


def _row_to_webhook(row: sqlite3.Row) -> Webhook:
    d = dict(row)
    d["enabled"] = bool(d.get("enabled", 0))
    return Webhook(**d)


def _build_send_body(
    webhook: Webhook,
    event: str,
    payload: dict[str, Any],
    event_id: str,
) -> tuple[bytes, dict[str, str]]:
    """Construit le body + headers à envoyer à un webhook donné.

    Pour les webhooks ``slack``, le body est un objet ``{"text": ...}``
    différent du body générique. La signature HMAC est calculée sur le
    body **réellement envoyé** (pas sur le body générique) pour qu'un
    receiver qui vérifie la signature voie une cohérence body↔digest.
    """
    if webhook.kind == "slack":
        send_body = json.dumps(
            {"text": f"[{event}] {json.dumps(payload, separators=(',', ':'))}"}
        ).encode("utf-8")
    else:
        send_body = json.dumps(
            {"event": event, "payload": payload, "ts": _now(), "id": event_id},
            separators=(",", ":"),
        ).encode("utf-8")
    headers = {
        "content-type": "application/json",
        # Idempotency hint pour les receivers : Celery peut retry, et le
        # même event-id permet de déduper côté receiver.
        "X-Logs-Analyzer-Event-Id": event_id,
        "X-Logs-Analyzer-Event": event,
    }
    if webhook.secret:
        headers["X-Logs-Analyzer-Signature"] = "sha256=" + sign_payload(webhook.secret, send_body)
    return send_body, headers


def deliver_to_webhook(
    webhook: Webhook,
    *,
    event: str,
    payload: dict[str, Any],
    timeout: float = 10.0,
    event_id: str | None = None,
) -> tuple[int | None, str | None]:
    """Délivre un event à un webhook **unique**. Retourne
    ``(status_code, error)``.

    Utilisé par :
    - ``deliver_event`` (fan-out tous les webhooks du projet).
    - ``services.alerts._deliver`` quand le rule a un ``webhook_id``
      cible — évite l'effet de bord d'envoyer à tous les webhooks
      abonnés à ``alert.fired`` (et de re-livrer chacun à chaque retry
      Celery).
    """
    if event not in SUPPORTED_EVENTS:
        raise ValueError(f"unsupported event: {event}")
    if not webhook.enabled:
        return None, "disabled"
    if webhook.event_set and event not in webhook.event_set:
        return None, "not-subscribed"
    if is_url_blocked(webhook.url):
        update_delivery(webhook.id, status_code=None, error="ssrf-blocked")
        return None, "ssrf-blocked"
    eid = event_id or str(uuidlib.uuid4())
    send_body, headers = _build_send_body(webhook, event, payload, eid)
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(webhook.url, content=send_body, headers=headers)
        update_delivery(webhook.id, status_code=resp.status_code, error=None)
        return resp.status_code, None
    except Exception as exc:
        update_delivery(webhook.id, status_code=None, error=str(exc)[:500])
        return None, str(exc)[:200]


def deliver_event(
    *,
    project_id: str,
    event: str,
    payload: dict[str, Any],
    timeout: float = 10.0,
    event_id: str | None = None,
) -> list[tuple[str, int | None, str | None]]:
    """Émet un événement à tous les webhooks actifs du projet.

    Retourne la liste de tuples (webhook_id, status_code, error). Le
    retry global (Celery autoretry) re-livrerait à **tous** les webhooks
    matchant, y compris ceux qui ont déjà réussi (= double notification).
    Pour les events ciblant un webhook unique (alerts via webhook_id),
    appeler :func:`deliver_to_webhook` directement.
    """
    if event not in SUPPORTED_EVENTS:
        raise ValueError(f"unsupported event: {event}")
    eid = event_id or str(uuidlib.uuid4())
    out: list[tuple[str, int | None, str | None]] = []
    for wh in list_webhooks(project_id):
        if not wh.enabled:
            continue
        if wh.event_set and event not in wh.event_set:
            continue
        code, err = deliver_to_webhook(
            wh, event=event, payload=payload, timeout=timeout, event_id=eid
        )
        out.append((wh.id, code, err))
    return out


def webhook_to_dict(w: Webhook) -> dict[str, Any]:
    d = asdict(w)
    return d
