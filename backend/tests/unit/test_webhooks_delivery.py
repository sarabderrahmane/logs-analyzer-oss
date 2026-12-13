"""Unit tests pour ``services.webhooks`` (livraison + signature + idempotency)."""

from __future__ import annotations

from typing import Any, ClassVar

import pytest

from logs_analyzer.services import webhooks


class _MockResponse:
    def __init__(self, status_code: int = 200) -> None:
        self.status_code = status_code


class _MockClient:
    """Capture la dernière requête POST envoyée."""

    instances: ClassVar[list[_MockClient]] = []

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.last_url: str | None = None
        self.last_body: bytes | None = None
        self.last_headers: dict[str, str] | None = None
        self.response_code = 200
        self.raise_on_post = False
        _MockClient.instances.append(self)

    def __enter__(self) -> _MockClient:
        return self

    def __exit__(self, *_: Any) -> None:
        pass

    def post(self, url: str, content: bytes, headers: dict[str, str]) -> _MockResponse:
        self.last_url = url
        self.last_body = content
        self.last_headers = headers
        if self.raise_on_post:
            raise ConnectionError("simulated network down")
        return _MockResponse(self.response_code)


@pytest.fixture(autouse=True)
def _reset_mock(monkeypatch: pytest.MonkeyPatch) -> None:
    _MockClient.instances.clear()
    monkeypatch.setattr(webhooks, "httpx", type("X", (), {"Client": _MockClient}))
    # SSRF guard fait du DNS lookup → bloque les URLs non résolues en
    # fail_closed. On bypass pour les tests (les URLs utilisées sont
    # fictives, le mock httpx les intercepte de toute façon).
    monkeypatch.setattr(webhooks, "is_url_blocked", lambda _url: False)
    from logs_analyzer.services import alerts as alerts_module

    monkeypatch.setattr(alerts_module, "is_url_blocked", lambda _url: False)


def _make_project_id(tmp_data_dir: Any) -> str:
    """Crée un projet pour FK ``webhooks.project_id``."""
    from logs_analyzer.services import tenancy

    p = tenancy.create_project(slug="test-proj", name="t")
    return p.id


def test_event_id_header_propagated_for_idempotency(tmp_data_dir: Any) -> None:
    """Codex P3 — chaque event POST inclut ``X-Logs-Analyzer-Event-Id``,
    et l'event-id passé en argument est respecté (pour retries Celery)."""
    pid = _make_project_id(tmp_data_dir)
    wh = webhooks.create_webhook(
        project_id=pid, url="https://example.com/hook", events=["alert.fired"]
    )
    webhooks.deliver_to_webhook(
        wh,
        event="alert.fired",
        payload={"k": "v"},
        event_id="evt-fixed-123",
    )
    sent = _MockClient.instances[-1]
    assert sent.last_headers is not None
    assert sent.last_headers["X-Logs-Analyzer-Event-Id"] == "evt-fixed-123"
    assert sent.last_headers["X-Logs-Analyzer-Event"] == "alert.fired"


def test_hmac_signature_computed_on_actual_send_body(tmp_data_dir: Any) -> None:
    """Codex P3 — pour Slack, le body envoyé est ``{"text": ...}``, pas
    le body générique. La signature doit matcher le body envoyé."""
    pid = _make_project_id(tmp_data_dir)
    wh = webhooks.create_webhook(
        project_id=pid,
        url="https://hooks.slack.com/services/x",
        kind="slack",
        secret="s3cret",
        events=["alert.fired"],
    )
    webhooks.deliver_to_webhook(wh, event="alert.fired", payload={"k": "v"})
    sent = _MockClient.instances[-1]
    assert sent.last_body is not None
    expected_sig = "sha256=" + webhooks.sign_payload("s3cret", sent.last_body)
    assert sent.last_headers is not None
    assert sent.last_headers["X-Logs-Analyzer-Signature"] == expected_sig


def test_deliver_to_webhook_skips_disabled_and_unsubscribed(
    tmp_data_dir: Any,
) -> None:
    pid = _make_project_id(tmp_data_dir)
    wh_disabled = webhooks.create_webhook(
        project_id=pid, url="https://e.com/a", events=["alert.fired"]
    )
    # Désactive en update direct (pas de update_webhook helper exposé).
    with webhooks._conn() as c:  # type: ignore[attr-defined]
        c.execute("UPDATE webhooks SET enabled = 0 WHERE id = ?", (wh_disabled.id,))
    wh_disabled.enabled = False
    code, err = webhooks.deliver_to_webhook(wh_disabled, event="alert.fired", payload={})
    assert (code, err) == (None, "disabled")
    assert _MockClient.instances == []

    wh_other = webhooks.create_webhook(
        project_id=pid,
        url="https://e.com/b",
        events=["ingest.completed"],
    )
    code, err = webhooks.deliver_to_webhook(wh_other, event="alert.fired", payload={})
    assert (code, err) == (None, "not-subscribed")
    assert _MockClient.instances == []


def test_alerts_deliver_targets_single_webhook_not_fan_out(
    tmp_data_dir: Any,
) -> None:
    """Codex P2 — quand rule.webhook_id est défini, _deliver doit cibler
    UNIQUEMENT ce webhook, pas tous les webhooks du projet abonnés à
    ``alert.fired`` (= double notification + double delivery sur retry).
    """
    from logs_analyzer.services import alerts as alerts_module

    pid = _make_project_id(tmp_data_dir)
    target = webhooks.create_webhook(
        project_id=pid, url="https://target.example/h", events=["alert.fired"]
    )
    _bystander = webhooks.create_webhook(
        project_id=pid,
        url="https://bystander.example/h",
        events=["alert.fired"],
    )

    class _Rule:
        id = "r"
        name = "r"
        kind = "no_new_logs_h"
        webhook_id = target.id
        webhook_url = None
        project_id = pid

    status = alerts_module._deliver(_Rule(), {"k": "v"})
    assert status.startswith("ok:")
    assert len(_MockClient.instances) == 1
    sent = _MockClient.instances[0]
    assert sent.last_url == "https://target.example/h"


def test_alerts_deliver_orphan_webhook_returns_failed(tmp_data_dir: Any) -> None:
    """Codex P2 — si rule.webhook_id pointe sur un webhook supprimé
    (orphan, pas de FK), le statut doit être explicite, pas un silent
    "skipped:no_match"."""
    from logs_analyzer.services import alerts as alerts_module

    pid = _make_project_id(tmp_data_dir)

    class _Rule:
        id = "r"
        name = "r"
        kind = "no_new_logs_h"
        webhook_id = "non-existent-webhook-id"
        webhook_url = None
        project_id = pid

    status = alerts_module._deliver(_Rule(), {"k": "v"})
    assert status == "failed:webhook_deleted"


def test_alerts_deliver_propagates_trigger_id_as_event_id(
    tmp_data_dir: Any,
) -> None:
    """Quand alerts._deliver est appelé avec event_id, le webhook reçoit
    bien cet event-id (= trigger_id) en header. Permet l'idempotency
    côté receiver sur les retries Celery."""
    from logs_analyzer.services import alerts as alerts_module

    pid = _make_project_id(tmp_data_dir)
    wh = webhooks.create_webhook(project_id=pid, url="https://t.example/h", events=["alert.fired"])

    class _Rule:
        id = "r"
        name = "r"
        kind = "no_new_logs_h"
        webhook_id = wh.id
        webhook_url = None
        project_id = pid

    alerts_module._deliver(_Rule(), {"k": "v"}, event_id="trigger-abc-123")
    sent = _MockClient.instances[-1]
    assert sent.last_headers is not None
    assert sent.last_headers["X-Logs-Analyzer-Event-Id"] == "trigger-abc-123"


def test_alerts_deliver_webhook_url_includes_event_id(
    tmp_data_dir: Any,
) -> None:
    """Pour le path ``webhook_url`` direct (sans webhook_id), les headers
    d'event-id doivent aussi être ajoutés."""
    from logs_analyzer.services import alerts as alerts_module

    class _Rule:
        id = "r"
        name = "r"
        kind = "no_new_logs_h"
        webhook_id = None
        webhook_url = "https://direct.example/h"
        project_id = None

    # `_deliver` utilise httpx directement (pas via services.webhooks),
    # donc je dois monkeypatch httpx dans alerts_module aussi.
    captured: dict[str, Any] = {}

    class _MockHttpxDirect:
        class Client:
            def __init__(self, **_: Any) -> None: ...

            def __enter__(self) -> _MockHttpxDirect.Client:
                return self

            def __exit__(self, *_: Any) -> None: ...

            def post(
                self,
                url: str,
                json: dict[str, Any],
                headers: dict[str, str],
            ) -> _MockResponse:
                captured["url"] = url
                captured["json"] = json
                captured["headers"] = headers
                return _MockResponse(200)

    import sys

    monkey = pytest.MonkeyPatch()
    try:
        monkey.setitem(sys.modules, "httpx", _MockHttpxDirect)  # type: ignore[arg-type]
        alerts_module._deliver(_Rule(), {"k": "v"}, event_id="trigger-zzz")
    finally:
        monkey.undo()

    assert captured.get("url") == "https://direct.example/h"
    assert captured["headers"]["X-Logs-Analyzer-Event-Id"] == "trigger-zzz"


def test_emit_event_async_fans_out_to_subscribed_webhooks_only(
    tmp_data_dir: Any,
) -> None:
    """T-B-52 — ``emit_event_async`` dispatch un task par webhook abonne
    a l'event, ignore les autres (desactives / non-abonnes) et partage le
    meme ``event_id`` entre tous les destinataires pour corellation."""
    from logs_analyzer.tasks.webhooks_task import emit_event_async

    pid = _make_project_id(tmp_data_dir)
    webhooks.create_webhook(
        project_id=pid,
        url="https://a.example/h",
        events=["ingest.completed"],
    )
    _other = webhooks.create_webhook(
        project_id=pid,
        url="https://b.example/h",
        events=["alert.fired"],  # pas abonne a ingest.completed
    )
    disabled = webhooks.create_webhook(
        project_id=pid,
        url="https://c.example/h",
        events=["ingest.completed"],
    )
    with webhooks._conn() as c:  # type: ignore[attr-defined]
        c.execute("UPDATE webhooks SET enabled = 0 WHERE id = ?", (disabled.id,))

    dispatched = emit_event_async(
        project_id=pid,
        event="ingest.completed",
        payload={"session_id": "abc", "total_hits": 42},
    )
    # Seul ``sub`` doit recevoir l'event en mode eager.
    assert dispatched == 1
    sent_urls = [c.last_url for c in _MockClient.instances if c.last_url]
    assert sent_urls == ["https://a.example/h"]
    # Header event-id present.
    sent = _MockClient.instances[-1]
    assert sent.last_headers is not None
    assert "X-Logs-Analyzer-Event-Id" in sent.last_headers


def test_emit_event_async_rejects_unsupported_event(tmp_data_dir: Any) -> None:
    """Event hors ``SUPPORTED_EVENTS`` -> ValueError, pas de dispatch."""
    from logs_analyzer.tasks.webhooks_task import emit_event_async

    pid = _make_project_id(tmp_data_dir)
    webhooks.create_webhook(project_id=pid, url="https://x.example/h", events=["ingest.completed"])
    with pytest.raises(ValueError, match="unsupported event"):
        emit_event_async(project_id=pid, event="not.a.real.event", payload={})
    assert _MockClient.instances == []


def test_deliver_webhook_task_retries_on_transport_failure(
    tmp_data_dir: Any,
) -> None:
    """T-B-52 — ``deliver_webhook`` Celery task raise sur erreur reseau,
    ce qui declenche ``autoretry_for=(Exception,)``. En mode eager, on
    observe l'exception remontee (Celery propage les retries en raise
    quand max_retries est atteint, et on a configure des retries lents
    qu'on n'attend pas — on verifie juste que la 1re tentative leve)."""
    from logs_analyzer.tasks.webhooks_task import deliver_webhook

    pid = _make_project_id(tmp_data_dir)
    wh = webhooks.create_webhook(
        project_id=pid, url="https://t.example/h", events=["ingest.completed"]
    )
    # Le prochain MockClient va raise ConnectionError au POST.
    for mc in _MockClient.instances:
        mc.raise_on_post = True
    # Patch le constructeur pour que tout nouveau client raise aussi.
    _MockClient.instances.clear()

    class _AlwaysFail(_MockClient):
        def __init__(self, *a: Any, **kw: Any) -> None:
            super().__init__(*a, **kw)
            self.raise_on_post = True

    import logs_analyzer.services.webhooks as wh_mod

    wh_mod.httpx = type("X", (), {"Client": _AlwaysFail})  # type: ignore[attr-defined]

    # En eager mode + autoretry, Celery retry jusqu'a max_retries puis raise.
    # On accepte n'importe quelle exception remontee (RuntimeError direct
    # avant retry, ou Retry/MaxRetriesExceededError selon la branche Celery).
    with pytest.raises(Exception):  # noqa: B017
        deliver_webhook(
            webhook_id=wh.id,
            event="ingest.completed",
            payload={"k": "v"},
            event_id="evt-x",
        )


def test_run_engine_emits_insight_created_event(tmp_data_dir: Any) -> None:
    """T-B-52 — ``run_engine`` declenche un POST vers les webhooks
    abonnes a ``insight.created`` quand des insights sont persistes.

    On utilise un pattern stub pour eviter de dependre de la DuckDB +
    fixture logs. Un seul insight suffit pour declencher l'event.
    """
    from logs_analyzer.insights import engine as engine_mod
    from logs_analyzer.insights.engine import InsightDraft
    from logs_analyzer.services import tenancy

    project = tenancy.create_project(slug="ins-proj", name="ins")
    # Cree une session attachee au projet — engine relit project_id depuis
    # ``metadata.get_session`` pour le fan-out.
    from logs_analyzer import metadata as _md

    sess = _md.create_session(label="t", site_url="https://example.com", project_id=project.id)
    webhooks.create_webhook(
        project_id=project.id,
        url="https://ins.example/h",
        events=["insight.created"],
    )

    class _StubPattern:
        name = "stub"

        def detect(self, _session_id: str) -> list[InsightDraft]:
            return [
                InsightDraft(
                    pattern="stub",
                    severity="major",
                    title="Stub insight",
                    summary="for test",
                    evidence={"category": "test"},
                    score=42,
                )
            ]

    items = engine_mod.run_engine(sess.id, patterns=[_StubPattern()])
    assert len(items) == 1
    # Le webhook doit avoir recu un POST.
    sent_urls = [c.last_url for c in _MockClient.instances if c.last_url]
    assert "https://ins.example/h" in sent_urls
    sent = next(c for c in _MockClient.instances if c.last_url == "https://ins.example/h")
    assert sent.last_headers is not None
    assert sent.last_headers["X-Logs-Analyzer-Event"] == "insight.created"


def test_alerts_deliver_webhook_project_mismatch(tmp_data_dir: Any) -> None:
    """Defense-in-depth — si la rule appartient au projet A mais le
    webhook_id appartient au projet B, on refuse au lieu de cross-tenant
    leak."""
    from logs_analyzer.services import alerts as alerts_module
    from logs_analyzer.services import tenancy

    proj_a = tenancy.create_project(slug="proj-a", name="A")
    proj_b = tenancy.create_project(slug="proj-b", name="B")
    wh_b = webhooks.create_webhook(
        project_id=proj_b.id, url="https://b.example/h", events=["alert.fired"]
    )

    class _Rule:
        id = "r"
        name = "r"
        kind = "no_new_logs_h"
        webhook_id = wh_b.id
        webhook_url = None
        project_id = proj_a.id  # mismatch !

    status = alerts_module._deliver(_Rule(), {"k": "v"})
    assert status == "failed:webhook_project_mismatch"
    assert _MockClient.instances == []
