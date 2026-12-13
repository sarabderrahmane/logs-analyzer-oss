"""Integration tests pour les exports planifiés (cron)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient


def _create_session(client: TestClient, *, processed: bool = True) -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    assert res.status_code in (200, 201), res.text
    sid = res.json()["id"]
    if processed:
        # L'API refuse la création d'un schedule tant que la session n'est
        # pas processed (cf _ensure_processed). On force le status via la
        # couche metadata pour les tests intégrés qui ne font pas d'upload.
        from logs_analyzer import metadata

        metadata.update_session(sid, status="processed")
    return sid


def test_create_export_schedule_persists_and_computes_next_run(
    client: TestClient,
) -> None:
    sid = _create_session(client)
    payload = {
        "cron": "0 9 * * 1",  # Lundi 09h00 UTC
        "resource": "top-urls",
        "fmt": "csv",
        "params": {"bot_family": "googlebot", "limit": 1000},
        "enabled": True,
    }
    res = client.post(f"/api/v1/sessions/{sid}/export-schedules", json=payload)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["cron"] == "0 9 * * 1"
    assert body["resource"] == "top-urls"
    assert body["fmt"] == "csv"
    assert body["enabled"] is True
    assert body["last_run_at"] is None
    assert body["last_job_id"] is None
    # next_run_at est calculé via croniter, ne doit pas être null.
    assert body["next_run_at"] is not None


def test_invalid_cron_returns_422(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/export-schedules",
        json={"cron": "not a cron", "resource": "top-urls", "fmt": "csv"},
    )
    assert res.status_code == 422, res.text


def test_invalid_resource_returns_422(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/export-schedules",
        json={"cron": "*/5 * * * *", "resource": "bogus", "fmt": "csv"},
    )
    assert res.status_code == 422


def test_list_returns_session_schedules_only(client: TestClient) -> None:
    sid_a = _create_session(client)
    sid_b = _create_session(client)
    for sid, label_resource in [(sid_a, "top-urls"), (sid_b, "by-template")]:
        client.post(
            f"/api/v1/sessions/{sid}/export-schedules",
            json={"cron": "0 0 * * *", "resource": label_resource, "fmt": "csv"},
        )
    res = client.get(f"/api/v1/sessions/{sid_a}/export-schedules")
    assert res.status_code == 200
    items = res.json()
    assert len(items) == 1
    assert items[0]["resource"] == "top-urls"


def test_patch_updates_cron_and_recomputes_next_run(client: TestClient) -> None:
    sid = _create_session(client)
    create = client.post(
        f"/api/v1/sessions/{sid}/export-schedules",
        json={"cron": "0 9 * * 1", "resource": "top-urls", "fmt": "csv"},
    ).json()
    initial_next = create["next_run_at"]

    res = client.patch(
        f"/api/v1/sessions/{sid}/export-schedules/{create['id']}",
        json={"cron": "*/5 * * * *", "enabled": False},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["cron"] == "*/5 * * * *"
    assert body["enabled"] is False
    # Le next_run_at a changé (croniter recalculé sur le nouveau cron).
    assert body["next_run_at"] != initial_next


def test_delete_removes_schedule(client: TestClient) -> None:
    sid = _create_session(client)
    sched = client.post(
        f"/api/v1/sessions/{sid}/export-schedules",
        json={"cron": "0 0 * * *", "resource": "stale", "fmt": "csv"},
    ).json()
    res = client.delete(f"/api/v1/sessions/{sid}/export-schedules/{sched['id']}")
    assert res.status_code == 204
    res2 = client.get(f"/api/v1/sessions/{sid}/export-schedules")
    assert res2.json() == []


def test_tick_due_schedules_fires_an_export_job(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Le tick beat doit enqueue un job d'export pour chaque schedule dû,
    avancer ``next_run_at``, et persister ``last_run_at`` + ``last_job_id``.
    """
    from logs_analyzer.services import export_scheduler

    sid = _create_session(client)
    sched = export_scheduler.create_schedule(
        session_id=sid,
        resource="top-urls",
        fmt="csv",
        cron="*/5 * * * *",
        params={"bot_family": "googlebot", "limit": 100},
    )
    # Force ``next_run_at`` à passé pour rendre le schedule éligible au tick
    # immédiat (sinon il est dans le futur de quelques minutes).
    past = (datetime.now(UTC) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    import sqlite3

    from logs_analyzer.config import metadata_db_path

    conn = sqlite3.connect(str(metadata_db_path()))
    conn.execute(
        "UPDATE export_schedules SET next_run_at = ? WHERE id = ?",
        (past, sched.id),
    )
    conn.commit()
    conn.close()

    dispatched: list[str] = []

    def _fake_dispatch(job_id: str) -> None:
        dispatched.append(job_id)

    result = export_scheduler.tick_due_schedules(dispatch=_fake_dispatch)
    assert result["processed"] == 1
    assert result["fired"] == 1
    assert result["errors"] == 0
    assert len(dispatched) == 1

    refreshed = export_scheduler.get_schedule(sched.id)
    assert refreshed is not None
    assert refreshed.last_run_at is not None
    assert refreshed.last_job_id == dispatched[0]
    # next_run_at a avancé strictement vers le futur.
    assert refreshed.next_run_at is not None
    assert refreshed.next_run_at > past


def test_tick_records_failure_when_dispatch_raises(
    client: TestClient,
) -> None:
    """Si le dispatch Celery foire (broker down), le tick ne refeu pas en
    boucle : ``next_run_at`` est avancé et l'erreur est comptée."""
    from logs_analyzer.services import export_scheduler

    sid = _create_session(client)
    sched = export_scheduler.create_schedule(
        session_id=sid,
        resource="top-urls",
        fmt="csv",
        cron="*/5 * * * *",
    )
    past = (datetime.now(UTC) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    import sqlite3

    from logs_analyzer.config import metadata_db_path

    conn = sqlite3.connect(str(metadata_db_path()))
    conn.execute(
        "UPDATE export_schedules SET next_run_at = ? WHERE id = ?",
        (past, sched.id),
    )
    conn.commit()
    conn.close()

    def _broken(job_id: str) -> None:
        raise ConnectionError("broker down")

    result = export_scheduler.tick_due_schedules(dispatch=_broken)
    assert result["processed"] == 1
    assert result["fired"] == 0
    assert result["errors"] == 1

    refreshed = export_scheduler.get_schedule(sched.id)
    assert refreshed is not None
    # next_run_at avancé même en cas d'erreur (anti-loop).
    assert refreshed.next_run_at is not None
    assert refreshed.next_run_at > past
    # Le job a été créé puis marqué 'failed' (cf P2 fix Codex review).
    # ``last_job_id`` pointe sur ce job pour permettre un retry manuel.
    assert refreshed.last_job_id is not None


def test_disabled_schedule_is_not_picked_up_by_tick(
    client: TestClient,
) -> None:
    from logs_analyzer.services import export_scheduler

    sid = _create_session(client)
    sched = export_scheduler.create_schedule(
        session_id=sid,
        resource="top-urls",
        fmt="csv",
        cron="*/5 * * * *",
        enabled=False,
    )
    past = (datetime.now(UTC) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    import sqlite3

    from logs_analyzer.config import metadata_db_path

    conn = sqlite3.connect(str(metadata_db_path()))
    conn.execute(
        "UPDATE export_schedules SET next_run_at = ? WHERE id = ?",
        (past, sched.id),
    )
    conn.commit()
    conn.close()

    dispatched: list[str] = []
    result = export_scheduler.tick_due_schedules(
        dispatch=lambda job_id: dispatched.append(job_id),
    )
    assert result["processed"] == 0
    assert dispatched == []


# ---------------------------------------------------------------------------
# Codex review fixes (P1/P2/P3)
# ---------------------------------------------------------------------------


def test_filters_clause_in_params_is_dropped(client: TestClient) -> None:
    """P1 — un schedule créé avec un ``filters_clause`` SQL brut dans les
    params doit voir ce champ DROPPED par la whitelist. Sans ça, le tick
    aurait injecté la clause au moment de l'export = SQL injection.
    """
    sid = _create_session(client)
    malicious = "1=1) UNION SELECT name FROM sqlite_master--"
    res = client.post(
        f"/api/v1/sessions/{sid}/export-schedules",
        json={
            "cron": "*/5 * * * *",
            "resource": "top-urls",
            "fmt": "csv",
            "params": {
                "bot_family": "googlebot",
                "filters_clause": malicious,
                "filters_params": [],
                "sort_field": "url_path; DROP TABLE log_hits--",
                "limit": 10,
            },
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    # Le champ métier (bot_family, limit) est conservé, les champs SQL bruts
    # (filters_clause, sort_field) sont retirés.
    assert "filters_clause" not in body["params"]
    assert "filters_params" not in body["params"]
    assert "sort_field" not in body["params"]
    assert body["params"].get("bot_family") == "googlebot"
    assert body["params"].get("limit") == 10


def test_sort_field_strict_check_at_create(
    client: TestClient,
) -> None:
    """P3 (Codex review) — un sort field hors whitelist doit échouer à la
    création (422) plutôt que d'être silencieusement remplacé par
    hits:desc au tick. L'utilisateur saurait sinon penser que son tri
    est appliqué alors qu'il ne l'est pas.
    """
    import pytest as _pytest

    from logs_analyzer.services import export_scheduler

    sid = _create_session(client)
    with _pytest.raises(ValueError, match="sort field"):
        export_scheduler.create_schedule(
            session_id=sid,
            resource="top-urls",
            fmt="csv",
            cron="*/5 * * * *",
            params={"sort": "url_path; DROP TABLE log_hits--:desc"},
        )


def test_sort_field_defensive_fallback_at_tick() -> None:
    """Le tick reste défensif : si un sort legacy traîne en base
    (pre-strict-check), parse_sort fallback au lieu de planter le tick.
    """
    from logs_analyzer.services import export_scheduler

    # Appel direct de _params_to_spec en bypass de validate_params,
    # pour simuler une row legacy.
    spec = export_scheduler._params_to_spec(
        resource="top-urls",
        fmt="csv",
        params={"sort": "evil_field:desc"},
    )
    assert spec.sort_field in {"hits", "days_crawled", "url_path"}


def test_invalid_regex_section_rejected_at_create(client: TestClient) -> None:
    """P1 — les regex passent par le garde-fou ReDoS, les sections par un
    isalnum strict. Un payload malicieux doit retourner 422.
    """
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/export-schedules",
        json={
            "cron": "*/5 * * * *",
            "resource": "top-urls",
            "fmt": "csv",
            "params": {"sections": ["blog/../etc"]},
        },
    )
    assert res.status_code == 422, res.text


def test_create_schedule_on_unprocessed_session_returns_409(
    client: TestClient,
) -> None:
    """P2 — refuser la création d'un schedule sur une session pas encore
    ingérée pour ne pas générer des exports vides au tick.
    """
    sid = _create_session(client, processed=False)
    res = client.post(
        f"/api/v1/sessions/{sid}/export-schedules",
        json={"cron": "*/5 * * * *", "resource": "top-urls", "fmt": "csv"},
    )
    assert res.status_code == 409, res.text


def test_patch_schedule_on_unprocessed_session_returns_409(
    client: TestClient,
) -> None:
    """P3 (Codex review) — PATCH doit refuser si la session passe en
    non-processed (cohérence avec POST). La session est rendue non-processed
    après création du schedule pour simuler un reset ingest.
    """
    from logs_analyzer import metadata

    sid = _create_session(client)
    create = client.post(
        f"/api/v1/sessions/{sid}/export-schedules",
        json={"cron": "*/5 * * * *", "resource": "top-urls", "fmt": "csv"},
    )
    assert create.status_code == 201, create.text
    schedule_id = create.json()["id"]

    # Repasse la session en uploaded.
    metadata.update_session(sid, status="uploaded")

    res = client.patch(
        f"/api/v1/sessions/{sid}/export-schedules/{schedule_id}",
        json={"enabled": False},
    )
    assert res.status_code == 409, res.text


def test_sort_direction_must_be_asc_or_desc(client: TestClient) -> None:
    """P3 (Codex review) — sort direction hors {asc, desc} doit être
    rejetée à la création."""
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/export-schedules",
        json={
            "cron": "*/5 * * * *",
            "resource": "top-urls",
            "fmt": "csv",
            "params": {"sort": "hits:weird"},
        },
    )
    assert res.status_code == 422, res.text


def test_tick_marks_job_failed_when_dispatch_breaks(
    client: TestClient,
) -> None:
    """P2 — si le dispatch Celery échoue au tick, on ne doit pas laisser un
    job 'queued' à vie : le tick marque le job en 'failed' pour qu'il soit
    visible dans le panneau d'historique et puisse être retry.
    """
    from logs_analyzer import jobs as jobs_mod
    from logs_analyzer.services import export_scheduler

    sid = _create_session(client)
    sched = export_scheduler.create_schedule(
        session_id=sid,
        resource="top-urls",
        fmt="csv",
        cron="*/5 * * * *",
    )
    past = (datetime.now(UTC) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    import sqlite3

    from logs_analyzer.config import metadata_db_path

    conn = sqlite3.connect(str(metadata_db_path()))
    conn.execute(
        "UPDATE export_schedules SET next_run_at = ? WHERE id = ?",
        (past, sched.id),
    )
    conn.commit()
    conn.close()

    def _broken(job_id: str) -> None:
        raise ConnectionError("broker down")

    result = export_scheduler.tick_due_schedules(dispatch=_broken)
    assert result["fired"] == 0
    assert result["errors"] == 1

    refreshed = export_scheduler.get_schedule(sched.id)
    assert refreshed is not None
    assert refreshed.last_job_id is not None  # job was created
    job = jobs_mod.get_job(refreshed.last_job_id)
    assert job is not None
    assert job.state == "failed", f"expected failed, got {job.state!r}"
    assert "dispatch failed" in (job.error or "")


def test_tick_atomic_claim_prevents_double_fire(
    client: TestClient,
) -> None:
    """P3 — deux ticks concurrents sur le même schedule dû ne déclenchent
    qu'un seul export grâce au compare-and-swap sur next_run_at.
    """
    from logs_analyzer.services import export_scheduler

    sid = _create_session(client)
    sched = export_scheduler.create_schedule(
        session_id=sid,
        resource="top-urls",
        fmt="csv",
        cron="*/5 * * * *",
    )
    past = (datetime.now(UTC) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    import sqlite3

    from logs_analyzer.config import metadata_db_path

    conn = sqlite3.connect(str(metadata_db_path()))
    conn.execute(
        "UPDATE export_schedules SET next_run_at = ? WHERE id = ?",
        (past, sched.id),
    )
    conn.commit()
    conn.close()

    # Simule deux ticks consécutifs sur le même état "dû" : on lit les
    # schedules dus AVANT que le 1er tick ne claim, puis on les passe au 2e.
    due_a = export_scheduler._due_schedules(datetime.now(UTC))
    assert len(due_a) == 1

    fired: list[str] = []
    result1 = export_scheduler.tick_due_schedules(
        dispatch=lambda jid: fired.append(jid),
    )
    assert result1["fired"] == 1

    # Le 2e tick lit le schedule avec next_run_at AVANCÉ par le 1er claim,
    # donc due renvoie vide. Pas de re-fire.
    result2 = export_scheduler.tick_due_schedules(
        dispatch=lambda jid: fired.append(jid),
    )
    assert result2["processed"] == 0
    assert len(fired) == 1


# ---------------------------------------------------------------------------
# Mini-passe : renforcement validate_params + alignement endpoints réels.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "param_payload,reason",
    [
        ({"status_min": 50}, "status_min < 100"),
        ({"status_max": 1000}, "status_max > 599"),
        ({"min_hits": -1}, "min_hits < 0"),
        ({"min_days": 0}, "min_days < 1"),
        ({"min_days": 400}, "min_days > 365"),
        ({"limit": 0}, "limit < 1"),
        ({"limit": 10_000_000}, "limit > 1M"),
        ({"bot_family": "Googlebot"}, "bot_family casse-mauvaise"),
        ({"bot_family": "1bot"}, "bot_family commence par chiffre"),
        ({"bot_family": "bot;DROP"}, "bot_family chars non valides"),
        ({"sort": "a:b:c"}, "sort: trop de ':'"),
        ({"sort": "x" * 200}, "sort > 128 chars"),
        ({"url_glob": "x" * 300}, "url_glob > 200"),
        ({"template": "x" * 300}, "template > 200"),
        ({"template_glob": "x" * 300}, "template_glob > 200"),
        ({"indexable": "yes"}, "indexable non bool"),
        ({"sections": ["bad/path"]}, "section pattern invalide"),
        ({"sections": ["ok"] * 33}, "sections > 32 items"),
    ],
)
def test_validate_params_rejects_out_of_range(
    client: TestClient, param_payload: dict, reason: str
) -> None:
    """validate_params doit retourner 422 sur toute valeur hors bornes des
    vrais endpoints (alignement /sessions/{id}/exports)."""
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/export-schedules",
        json={
            "cron": "*/5 * * * *",
            "resource": "top-urls",
            "fmt": "csv",
            "params": param_payload,
        },
    )
    assert res.status_code == 422, f"{reason} should be rejected, got {res.status_code}"


def test_validate_params_accepts_aligned_values(client: TestClient) -> None:
    """Sanity : tous les params alignés sur les vrais endpoints passent."""
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/export-schedules",
        json={
            "cron": "*/5 * * * *",
            "resource": "top-urls",
            "fmt": "csv",
            "params": {
                "url_glob": "/blog/%",
                "sections": ["blog", "produit-v2"],
                "bot_family": "googlebot",
                "status_min": 200,
                "status_max": 299,
                "template": "article",
                "template_glob": "ar%",
                "indexable": True,
                "sort": "hits:desc",
                "min_hits": 10,
                "min_days": 30,
                "limit": 1000,
            },
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    # Tous les champs whitelistés sont conservés.
    assert body["params"]["url_glob"] == "/blog/%"
    assert body["params"]["sections"] == ["blog", "produit-v2"]
    assert body["params"]["status_min"] == 200
    assert body["params"]["limit"] == 1000


def test_segment_filters_only_apply_to_top_urls_and_by_template() -> None:
    """Alignement : top-urls / by-template combinent URL + segment dans la
    clause ; orphans / stale / sample-hits n'ont que les URL filters."""
    from logs_analyzer.services import export_scheduler

    params = {
        "url_glob": "/blog/%",
        "status_min": 200,
        "template": "article",
        "indexable": True,
    }
    spec_top = export_scheduler._params_to_spec(resource="top-urls", fmt="csv", params=params)
    assert "status >= ?" in spec_top.filters_clause
    assert "page_template" in spec_top.filters_clause
    assert "page_indexable" in spec_top.filters_clause
    assert 200 in (spec_top.filters_params or [])

    spec_orphans = export_scheduler._params_to_spec(resource="orphans", fmt="csv", params=params)
    # Orphans n'expose pas segment, donc status/template/indexable NE
    # doivent PAS apparaître dans la clause — seule l'URL filter passe.
    assert "status >= ?" not in spec_orphans.filters_clause
    assert "page_template" not in spec_orphans.filters_clause
    assert "page_indexable" not in spec_orphans.filters_clause
    assert "url_path LIKE ?" in spec_orphans.filters_clause


def test_sample_hits_keeps_legacy_status_url_glob_on_spec() -> None:
    """Pour sample-hits, status_min/max et url_glob doivent passer en
    *legacy fields* du spec (cf rows_for_export), pas dans la clause."""
    from logs_analyzer.services import export_scheduler

    spec = export_scheduler._params_to_spec(
        resource="sample-hits",
        fmt="csv",
        params={"status_min": 200, "status_max": 299, "url_glob": "/x/%"},
    )
    assert spec.status_min == 200
    assert spec.status_max == 299
    assert spec.url_glob == "/x/%"
    # La clause contient juste le LIKE url filter, pas le status.
    assert "status >= ?" not in spec.filters_clause
