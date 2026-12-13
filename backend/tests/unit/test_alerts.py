"""Unit tests pour le moteur d'alertes (Phase F)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from logs_analyzer import metadata
from logs_analyzer.schema import LogHit
from logs_analyzer.services.alerts import (
    AlertKind,
    create_rule,
    delete_rule,
    evaluate_rule,
    get_rule,
    list_rules,
    list_triggers,
    update_rule,
)
from logs_analyzer.storage import init_db, insert_hits


def _hit(ts: datetime, *, status: int = 200, family: str = "googlebot", path: str = "/p") -> LogHit:
    return LogHit(
        ts=ts,
        method="GET",
        url_path=path,
        url_query="",
        status=status,
        bytes_sent=100,
        response_time_ms=10,
        client_ip="1.2.3.4",
        user_agent="UA",
        referer="",
        bot_family=family,
        bot_subtype="",
        bot_verified=True,
        bot_spoofed=False,
    )


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


def test_create_and_list_rule(tmp_data_dir) -> None:
    rule = create_rule(
        name="Hits dropped",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
    )
    assert rule.id
    assert rule.enabled is True
    rules = list_rules()
    assert len(rules) == 1
    assert rules[0].id == rule.id


def test_update_rule(tmp_data_dir) -> None:
    r = create_rule(
        name="x",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
    )
    upd = update_rule(r.id, name="renamed", enabled=False)
    assert upd is not None
    assert upd.name == "renamed"
    assert upd.enabled is False


def test_delete_rule(tmp_data_dir) -> None:
    r = create_rule(
        name="x",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
    )
    assert delete_rule(r.id) is True
    assert get_rule(r.id) is None
    assert delete_rule(r.id) is False


def test_invalid_kind_raises(tmp_data_dir) -> None:
    with pytest.raises(ValueError):
        create_rule(
            name="x",
            kind="bogus",
            threshold=0.0,
            window_hours=1,
        )


# ---------------------------------------------------------------------------
# Evaluator
# ---------------------------------------------------------------------------


def test_evaluate_no_session_returns_no_trigger(tmp_data_dir) -> None:
    r = create_rule(
        name="x",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
    )
    res = evaluate_rule(r)
    assert res.triggered is False
    assert "no target_session_id" in res.reason


def test_no_new_logs_triggers_when_empty(tmp_data_dir) -> None:
    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    r = create_rule(
        name="x",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
    )
    res = evaluate_rule(r)
    assert res.triggered is True
    assert res.sample_size == 0


def test_no_new_logs_does_not_trigger_with_recent_hits(tmp_data_dir) -> None:
    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    insert_hits(sess.id, [_hit(datetime.now(UTC) - timedelta(minutes=5))])
    r = create_rule(
        name="x",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
    )
    res = evaluate_rule(r)
    assert res.triggered is False
    assert res.sample_size >= 1


def test_no_googlebot_window(tmp_data_dir) -> None:
    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    # Hit ancien (avant fenêtre de 1h) → ne compte pas dans la fenêtre
    insert_hits(sess.id, [_hit(datetime.now(UTC) - timedelta(hours=10))])
    r = create_rule(
        name="x",
        kind=AlertKind.NO_GOOGLEBOT_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
    )
    res = evaluate_rule(r)
    assert res.triggered is True


def test_googlebot_5xx_pct_triggers_above_threshold(tmp_data_dir) -> None:
    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    now = datetime.now(UTC)
    hits = [
        _hit(now, status=200),
        _hit(now, status=500),
        _hit(now, status=503),
        _hit(now, status=200),
    ]
    insert_hits(sess.id, hits)
    r = create_rule(
        name="x",
        kind=AlertKind.GOOGLEBOT_5XX_PCT.value,
        threshold=25.0,  # seuil 25 %
        window_hours=1,
        min_sample_size=4,
        target_session_id=sess.id,
    )
    res = evaluate_rule(r)
    assert res.value == 50.0
    assert res.triggered is True


def test_googlebot_5xx_pct_min_sample_size_skips(tmp_data_dir) -> None:
    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    insert_hits(sess.id, [_hit(datetime.now(UTC), status=500)])
    r = create_rule(
        name="x",
        kind=AlertKind.GOOGLEBOT_5XX_PCT.value,
        threshold=10.0,
        window_hours=1,
        min_sample_size=10,
        target_session_id=sess.id,
    )
    res = evaluate_rule(r)
    assert res.triggered is False
    assert "sample_too_small" in res.reason


def test_evaluate_and_fire_records_trigger(tmp_data_dir) -> None:
    from logs_analyzer.services.alerts import evaluate_and_fire

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    r = create_rule(
        name="x",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
        # Pas de webhook → delivery skipped:no_channel
    )
    result, trigger = evaluate_and_fire(r)
    assert result.triggered is True
    assert trigger is not None
    triggers = list_triggers(r.id)
    assert len(triggers) == 1
    assert triggers[0].delivery_status == "skipped:no_channel"


def test_evaluate_and_fire_resolves_when_metric_drops(tmp_data_dir) -> None:
    """T-B-53 — état machine ``ok | firing``.

    1) Session vide → no_new_logs_h fire (state passe de ``ok`` à ``firing``).
    2) On insère un hit récent → la même rule ne match plus.
    3) Re-evaluate → state passe à ``ok``, aucune nouvelle ligne trigger
       n'est créée, ``last_state`` est mis à jour.
    """
    from logs_analyzer.services.alerts import evaluate_and_fire

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    r = create_rule(
        name="5xx hot",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
        cooldown_minutes=0,  # ne pollue pas le test de transition
    )
    assert r.last_state == "ok"

    # 1) Fire initial — state -> firing.
    _r1, t1 = evaluate_and_fire(r)
    assert t1 is not None
    fired = get_rule(r.id)
    assert fired is not None
    assert fired.last_state == "firing"

    # 2) Insert un hit dans la fenêtre → la rule ne match plus.
    insert_hits(sess.id, [_hit(datetime.now(UTC) - timedelta(minutes=5))])

    # 3) Re-evaluate avec la rule refresh — résolution.
    _r2, t2 = evaluate_and_fire(fired)
    assert t2 is None  # pas de nouveau trigger row pour la résolution
    resolved = get_rule(r.id)
    assert resolved is not None
    assert resolved.last_state == "ok"
    # Pas de nouveau trigger : on garde celui de la phase firing.
    assert len(list_triggers(r.id)) == 1


def test_evaluate_does_not_resolve_when_already_ok(tmp_data_dir) -> None:
    """T-B-53 — ne tente PAS de _resolve_and_notify quand state était déjà
    ``ok`` (= pas de webhook spam au démarrage avec règles non firing).

    On insère un hit récent dès le départ → la rule ne fire jamais → après
    deux évaluations, state reste 'ok' et 0 trigger persisté.
    """
    from logs_analyzer.services.alerts import evaluate_and_fire

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    insert_hits(sess.id, [_hit(datetime.now(UTC) - timedelta(minutes=5))])
    r = create_rule(
        name="x",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
    )

    _r1, t1 = evaluate_and_fire(r)
    refreshed = get_rule(r.id)
    assert refreshed is not None
    assert t1 is None
    assert refreshed.last_state == "ok"

    _r2, t2 = evaluate_and_fire(refreshed)
    again = get_rule(r.id)
    assert again is not None
    assert t2 is None
    assert again.last_state == "ok"
    assert list_triggers(r.id) == []


def test_evaluate_and_fire_respects_cooldown(tmp_data_dir) -> None:
    from logs_analyzer.services.alerts import evaluate_and_fire

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    r = create_rule(
        name="x",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
        cooldown_minutes=60,
    )
    _r1, t1 = evaluate_and_fire(r)
    assert t1 is not None
    # Re-fire immédiat → bloqué par cooldown
    refreshed = get_rule(r.id)
    assert refreshed is not None
    _r2, t2 = evaluate_and_fire(refreshed)
    assert t2 is None
    assert len(list_triggers(r.id)) == 1


# ---------------------------------------------------------------------------
# Codex review : atomic claim + threshold bounds.
# ---------------------------------------------------------------------------


def test_threshold_must_be_finite_and_non_negative(tmp_data_dir) -> None:
    """NaN / Infinity / valeurs négatives doivent être rejetées."""
    for bad in (float("nan"), float("inf"), -1.0):
        with pytest.raises(ValueError, match="threshold"):
            create_rule(
                name="x",
                kind=AlertKind.GOOGLEBOT_5XX_PCT.value,
                threshold=bad,
                window_hours=1,
            )


def test_threshold_for_pct_kinds_capped_at_100(tmp_data_dir) -> None:
    """Les kinds *_pct attendent une valeur 0..100 (cf docstring)."""
    with pytest.raises(ValueError, match="percentage"):
        create_rule(
            name="x",
            kind=AlertKind.GOOGLEBOT_5XX_PCT.value,
            threshold=150.0,
            window_hours=1,
        )
    with pytest.raises(ValueError, match="percentage"):
        create_rule(
            name="x",
            kind=AlertKind.CRAWL_LOG_MISMATCH_PCT.value,
            threshold=101.0,
            window_hours=1,
        )


def test_threshold_for_count_kinds_can_exceed_100(tmp_data_dir) -> None:
    """Les kinds non-pct utilisent threshold librement (ou l'ignorent)."""
    # Ces kinds vérifient `n == 0`, pas threshold — on accepte juste une
    # valeur >= 0 finie.
    r = create_rule(
        name="x",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=12345.0,
        window_hours=1,
    )
    assert r.threshold == 12345.0


def test_patch_revalidates_threshold_with_new_kind(tmp_data_dir) -> None:
    """Si on switch un kind count → pct via PATCH, le threshold existant
    doit être re-validé contre les nouvelles bornes (même si threshold
    n'est pas dans le payload PATCH)."""
    r = create_rule(
        name="x",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=200.0,  # OK pour count kind
        window_hours=1,
    )
    with pytest.raises(ValueError, match="percentage"):
        update_rule(r.id, kind=AlertKind.GOOGLEBOT_5XX_PCT.value)


def test_async_delivery_creates_trigger_then_patches_status(
    tmp_data_dir,
) -> None:
    """Codex P3 — async_delivery=True : le trigger est créé en "queued"
    puis la task ``logs_analyzer.alerts.deliver`` patche le statut final
    (en eager mode, sync — donc état final visible immédiatement).
    """
    from logs_analyzer.services.alerts import evaluate_and_fire

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    r = create_rule(
        name="x",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
        # Pas de webhook → _deliver retourne skipped:no_channel (pas
        # de "failed:" donc pas de retry Celery → test rapide).
    )
    result, trigger = evaluate_and_fire(r, async_delivery=True)
    assert result.triggered is True
    assert trigger is not None
    # En eager mode, la deliver task a tourné sync : delivery_status
    # final visible immédiatement (pas "queued").
    triggers = list_triggers(r.id)
    assert len(triggers) == 1
    assert triggers[0].delivery_status == "skipped:no_channel"


def test_async_delivery_handles_broker_down(tmp_data_dir, monkeypatch) -> None:
    """Codex P3 — si ``deliver_alert.delay()`` lève (broker hors-ligne),
    le trigger row ne reste pas "queued" à vie : il est patché en
    ``failed:dispatch:<type>``.
    """
    from logs_analyzer.services import alerts as alerts_module
    from logs_analyzer.services.alerts import evaluate_and_fire

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    r = create_rule(
        name="x",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
    )

    # Patch deliver_alert.delay pour simuler un broker down.
    def _broken_delay(*_args, **_kwargs):  # type: ignore[no-untyped-def]
        raise ConnectionError("redis unreachable")

    from logs_analyzer.tasks import alerts_task

    monkeypatch.setattr(alerts_task.deliver_alert, "delay", _broken_delay)

    result, trigger = evaluate_and_fire(r, async_delivery=True)
    assert result.triggered is True
    assert trigger is not None
    triggers = list_triggers(r.id)
    assert len(triggers) == 1
    assert triggers[0].delivery_status is not None
    assert triggers[0].delivery_status.startswith("failed:dispatch:")
    assert "ConnectionError" in triggers[0].delivery_status

    # Sanity : on n'a pas perturbé le module alerts (référence pour ruff).
    assert alerts_module is not None


def test_manual_evaluate_keeps_sync_delivery(tmp_data_dir) -> None:
    """API contract : /alerts/{id}/evaluate doit retourner le statut HTTP
    réel, pas "queued". Donc evaluate_and_fire(async_delivery=False — le
    défaut) garde la livraison sync.
    """
    from logs_analyzer.services.alerts import evaluate_and_fire

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    r = create_rule(
        name="x",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
    )
    _result, trigger = evaluate_and_fire(r)  # async_delivery=False par défaut
    assert trigger is not None
    # Sync : statut final tout de suite, jamais "queued".
    assert trigger.delivery_status == "skipped:no_channel"


def test_atomic_claim_prevents_double_fire(tmp_data_dir) -> None:
    """Codex P3 — deux ``evaluate_and_fire`` concurrents sur la même rule
    ne créent qu'un seul trigger grâce au CAS sur ``last_triggered_at``.
    """
    from logs_analyzer.services.alerts import evaluate_and_fire

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    r = create_rule(
        name="race",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
        cooldown_minutes=60,
    )

    # Simule deux ticks concurrents : on appelle evaluate_and_fire
    # successivement avec deux copies de la rule lues au même instant
    # (donc avec last_triggered_at=NULL pour les deux).
    r_copy_a = get_rule(r.id)
    r_copy_b = get_rule(r.id)
    assert r_copy_a is not None and r_copy_b is not None

    _, t1 = evaluate_and_fire(r_copy_a)
    _, t2 = evaluate_and_fire(r_copy_b)

    fired = [t for t in (t1, t2) if t is not None]
    assert len(fired) == 1, "claim atomique ratée : deux fire en parallèle"
    assert len(list_triggers(r.id)) == 1


# ---------------------------------------------------------------------------
# Celery task layer (tasks/alerts_task.py)
# ---------------------------------------------------------------------------


def test_tick_alerts_evaluates_only_enabled_rules(tmp_data_dir) -> None:
    """``tick_alerts`` n'évalue que les rules ``enabled=True`` et retourne
    un résumé cohérent (evaluated/fired/errors)."""
    from logs_analyzer.tasks.alerts_task import tick_alerts

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    r_fire = create_rule(
        name="fire",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
    )
    r_off = create_rule(
        name="off",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
        enabled=False,
    )
    summary = tick_alerts.run()
    assert summary["evaluated"] == 1
    assert summary["fired"] == 1
    assert summary["errors"] == 0
    assert len(list_triggers(r_fire.id)) == 1
    assert list_triggers(r_off.id) == []


def test_tick_alerts_counts_per_rule_errors(tmp_data_dir, monkeypatch) -> None:
    """Une exception dans ``evaluate_and_fire`` pour une rule ne tue pas
    le tick : ``errors`` est incrémenté, les autres rules continuent."""
    from logs_analyzer.services import alerts as alerts_service
    from logs_analyzer.tasks.alerts_task import tick_alerts

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    create_rule(
        name="boom",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
    )

    def _boom(_rule: Any, **_kw: Any) -> None:
        raise RuntimeError("eval boom")

    monkeypatch.setattr(alerts_service, "evaluate_and_fire", _boom)
    summary = tick_alerts.run()
    assert summary["evaluated"] == 1
    assert summary["fired"] == 0
    assert summary["errors"] == 1


def test_deliver_alert_skips_when_rule_deleted(tmp_data_dir) -> None:
    """Race-condition : la rule est supprimée entre la création du trigger
    queued et l'exécution de ``deliver_alert``. La task ne plante pas, elle
    retourne ``skipped:rule_deleted``."""
    from logs_analyzer.tasks.alerts_task import deliver_alert

    out = deliver_alert.run("nonexistent-rule-id", "fake-trigger-id", {"k": "v"})
    assert out == {"status": "skipped", "reason": "rule_deleted"}


def test_deliver_alert_raises_on_http_failed(tmp_data_dir, monkeypatch) -> None:
    """Quand ``_deliver`` renvoie ``failed:*`` (5xx/timeout), ``deliver_alert``
    raise une ``RuntimeError`` pour déclencher l'autoretry Celery. Le
    ``delivery_status`` du trigger est patché en ``failed:...`` AVANT le raise
    (sinon le retry repartirait sans trace côté DB)."""
    from logs_analyzer.services import alerts as alerts_service
    from logs_analyzer.services.alerts import _record_trigger, evaluate_rule
    from logs_analyzer.tasks.alerts_task import deliver_alert

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    r = create_rule(
        name="x",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
    )
    result = evaluate_rule(r)
    assert result.triggered
    trig = _record_trigger(r, result, delivery_status="queued")

    monkeypatch.setattr(alerts_service, "_deliver", lambda _r, _p, event_id=None: "failed:http_500")

    with pytest.raises(RuntimeError, match="failed:http_500"):
        deliver_alert.run(r.id, trig.id, {})

    # Le trigger doit refléter le statut failed avant le raise.
    triggers = list_triggers(r.id)
    assert len(triggers) == 1
    assert triggers[0].delivery_status == "failed:http_500"


# ---------------------------------------------------------------------------
# Phase 6.4 — anomalie de crawl vs baseline saisonnière (jour de semaine)
# ---------------------------------------------------------------------------

from datetime import date  # noqa: E402


def _bot_hits(day: date, hours: dict[int, int], family: str = "googlebot") -> list[LogHit]:
    """Construit des hits Googlebot pour ``day``, ``count`` hits par heure."""
    out: list[LogHit] = []
    for hour, count in hours.items():
        for _ in range(count):
            out.append(
                _hit(datetime(day.year, day.month, day.day, hour, 30, tzinfo=UTC), family=family)
            )
    return out


def _anomaly_rule(sess_id: str, *, threshold: float = 2.0, min_baseline: int = 0):
    return create_rule(
        name="anomaly",
        kind=AlertKind.GOOGLEBOT_CRAWL_ANOMALY.value,
        threshold=threshold,
        window_hours=24,
        min_sample_size=min_baseline,
        target_session_id=sess_id,
    )


def test_anomaly_sharp_drop_triggers_std0(tmp_data_dir) -> None:
    """Baseline stable (std=0), chute franche → déclenche."""
    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    observed = date(2026, 5, 4)  # lundi
    hits: list[LogHit] = []
    for k in (1, 2, 3):  # 3 lundis precedents, 20 hits chacun a l'heure 0
        hits += _bot_hits(observed - timedelta(days=7 * k), {0: 20})
    hits += _bot_hits(observed, {5: 2})  # jour observe : 2 hits (chute franche)
    insert_hits(sess.id, hits)

    res = evaluate_rule(_anomaly_rule(sess.id))
    assert res.triggered is True
    assert res.payload["baseline_mean"] == 20.0
    assert res.payload["baseline_std"] == 0.0


def test_anomaly_zscore_drop_triggers(tmp_data_dir) -> None:
    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    observed = date(2026, 5, 4)
    hits: list[LogHit] = []
    for k, count in ((1, 18), (2, 20), (3, 22)):  # mean 20, std 2
        hits += _bot_hits(observed - timedelta(days=7 * k), {0: count})
    hits += _bot_hits(observed, {5: 5})  # z = (5-20)/2 = -7.5
    insert_hits(sess.id, hits)

    res = evaluate_rule(_anomaly_rule(sess.id, threshold=2.0))
    assert res.triggered is True
    assert res.value == -7.5


def test_anomaly_normal_volume_no_trigger(tmp_data_dir) -> None:
    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    observed = date(2026, 5, 4)
    hits: list[LogHit] = []
    for k, count in ((1, 18), (2, 20), (3, 22)):
        hits += _bot_hits(observed - timedelta(days=7 * k), {0: count})
    hits += _bot_hits(observed, {5: 19})  # z = -0.5, sous le seuil de 2 sigma
    insert_hits(sess.id, hits)

    res = evaluate_rule(_anomaly_rule(sess.id, threshold=2.0))
    assert res.triggered is False


def test_anomaly_insufficient_baseline_no_trigger(tmp_data_dir) -> None:
    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    observed = date(2026, 5, 4)
    hits = _bot_hits(observed - timedelta(days=7), {0: 20})  # 1 seul lundi de baseline
    hits += _bot_hits(observed, {5: 1})
    insert_hits(sess.id, hits)

    res = evaluate_rule(_anomaly_rule(sess.id))
    assert res.triggered is False
    assert "insufficient_baseline" in res.reason


def test_anomaly_partial_last_day_truncation(tmp_data_dir) -> None:
    """Le jour observe partiel ne doit pas paraitre en chute : les jours
    de baseline sont tronques a la meme plage horaire (bord de fenetre)."""
    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    observed = date(2026, 5, 4)
    hits: list[LogHit] = []
    # Baseline : matin (heures 0-5) ~10 hits + grosse apres-midi (heures 10-23).
    for k, morning in ((1, 9), (2, 10), (3, 11)):
        day = observed - timedelta(days=7 * k)
        hits += _bot_hits(day, {0: morning})  # matin
        hits += _bot_hits(day, {12: 100})  # apres-midi (hors plage observee)
    # Jour observe : partiel, seulement le matin (heures 0-5), volume normal.
    hits += _bot_hits(observed, {5: 10})
    insert_hits(sess.id, hits)

    res = evaluate_rule(_anomaly_rule(sess.id, threshold=2.0))
    # Sans troncature : baseline ~110 vs 10 → fausse chute. Avec troncature
    # (heures <= 5) : baseline [9,10,11] vs 10 → pas d'anomalie.
    assert res.triggered is False
    assert res.payload["baseline_mean"] == 10.0


# ---------------------------------------------------------------------------
# Phase 6.4 étape 2 — accusé de réception / résolution manuelle
# ---------------------------------------------------------------------------


def _firing_rule(sess_id: str, *, cooldown: int = 0):
    """Règle no_new_logs sur une session vide → déclenche immédiatement."""
    return create_rule(
        name="ack-test",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess_id,
        cooldown_minutes=cooldown,
    )


def test_ack_and_unack(tmp_data_dir) -> None:
    from logs_analyzer.services.alerts import ack_rule, get_rule, unack_rule

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    r = _firing_rule(sess.id)
    acked = ack_rule(r.id, actor="alice")
    assert acked is not None
    assert acked.acked_at is not None
    assert acked.acked_by == "alice"
    assert get_rule(r.id).acked_at is not None

    unacked = unack_rule(r.id)
    assert unacked is not None
    assert unacked.acked_at is None
    assert unacked.acked_by is None

    assert ack_rule("does-not-exist", actor="x") is None


def test_ack_suppresses_renotification(tmp_data_dir) -> None:
    from logs_analyzer.services.alerts import ack_rule, evaluate_and_fire

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    r = _firing_rule(sess.id, cooldown=0)  # cooldown 0 → seul l'ack peut suppr.

    _res, trig = evaluate_and_fire(r)
    assert trig is not None  # 1er fire
    assert len(list_triggers(r.id)) == 1

    ack_rule(r.id, actor="bob")
    r2 = get_rule(r.id)
    assert r2.last_state == "firing"
    _res2, trig2 = evaluate_and_fire(r2)
    assert trig2 is None  # supprimé par l'accusé malgré cooldown 0
    assert len(list_triggers(r.id)) == 1


def test_auto_resolution_clears_ack(tmp_data_dir) -> None:
    from datetime import datetime as _dt

    from logs_analyzer.services.alerts import ack_rule, evaluate_and_fire, get_rule

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    r = _firing_rule(sess.id, cooldown=0)
    evaluate_and_fire(r)
    ack_rule(r.id, actor="carol")
    assert get_rule(r.id).acked_at is not None

    # Un hit récent → no_new_logs ne déclenche plus → firing → ok.
    insert_hits(sess.id, [_hit(_dt.now(UTC))])
    evaluate_and_fire(get_rule(r.id))
    resolved = get_rule(r.id)
    assert resolved.last_state == "ok"
    assert resolved.acked_at is None  # ack effacé par la résolution


def test_manual_resolution(tmp_data_dir) -> None:
    from logs_analyzer.services.alerts import (
        evaluate_and_fire,
        get_rule,
        resolve_rule_manually,
    )

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    r = _firing_rule(sess.id, cooldown=0)
    evaluate_and_fire(r)
    assert get_rule(r.id).last_state == "firing"

    resolved = resolve_rule_manually(r.id, actor="dora")
    assert resolved is not None
    assert resolved.last_state == "ok"
    assert resolved.resolved_by == "dora"
    assert resolved.resolved_at is not None
    assert resolve_rule_manually("nope", actor="x") is None


# ---------------------------------------------------------------------------
# Phase 6.4 étape 3 — alertes scopées à un segment nommé
# ---------------------------------------------------------------------------


def _make_segment(session_id: str, params: dict) -> str:
    """Insère un segment nommé minimal et retourne son id."""
    import json as _json
    import uuid as _uuid

    from logs_analyzer.services.alerts import _conn

    sid = _uuid.uuid4().hex[:12]
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    with _conn() as c:
        c.execute(
            "INSERT INTO segments (id, name, description, scope, session_id, "
            "project_id, params_json, version, created_by, created_at, updated_at) "
            "VALUES (?, ?, NULL, 'session', ?, NULL, ?, 1, NULL, ?, ?)",
            (sid, "seg", session_id, _json.dumps(params), now, now),
        )
    return sid


def test_alert_scoped_to_segment_narrows(tmp_data_dir) -> None:
    """no_googlebot dans un segment /produit : hits ailleurs → déclenche."""
    from logs_analyzer.services.alerts import evaluate_rule

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    now = datetime.now(UTC)
    insert_hits(sess.id, [_hit(now, path="/blog/a"), _hit(now, path="/blog/b")])
    seg = _make_segment(sess.id, {"section": "produit"})

    scoped = create_rule(
        name="no gb produit",
        kind=AlertKind.NO_GOOGLEBOT_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
        segment_id=seg,
    )
    assert scoped.segment_id == seg
    assert evaluate_rule(scoped).triggered is True

    unscoped = create_rule(
        name="no gb global",
        kind=AlertKind.NO_GOOGLEBOT_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
    )
    assert evaluate_rule(unscoped).triggered is False


def test_alert_segment_metric_filter(tmp_data_dir) -> None:
    """5xx scopé aux pages à forte marge via metric_filter."""
    from logs_analyzer.services.alerts import evaluate_rule
    from logs_analyzer.services.url_metrics import import_csv

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    now = datetime.now(UTC)
    insert_hits(
        sess.id,
        [_hit(now, status=500, path="/riche"), _hit(now, status=200, path="/pauvre")],
    )
    import_csv(sess.id, b"url,marge\n/riche,80\n/pauvre,3\n")
    seg = _make_segment(sess.id, {"metric_filter": "marge>=50"})

    rule = create_rule(
        name="5xx riche",
        kind=AlertKind.GOOGLEBOT_5XX_PCT.value,
        threshold=50.0,
        window_hours=1,
        min_sample_size=1,
        target_session_id=sess.id,
        segment_id=seg,
    )
    res = evaluate_rule(rule)
    assert res.triggered is True
    assert res.value == 100.0


def test_alert_segment_not_found_does_not_fire(tmp_data_dir) -> None:
    from logs_analyzer.services.alerts import evaluate_rule

    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    r = create_rule(
        name="ghost seg",
        kind=AlertKind.NO_NEW_LOGS_H.value,
        threshold=0.0,
        window_hours=1,
        target_session_id=sess.id,
        segment_id="does-not-exist",
    )
    res = evaluate_rule(r)
    assert res.triggered is False
    assert res.reason == "segment_not_found"
