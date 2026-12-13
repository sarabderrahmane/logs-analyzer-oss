"""T-B-35 — CRUD session_schedules + cron validation."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _create_session(client: TestClient) -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    return res.json()["id"]


def test_create_schedule_returns_next_run(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/schedules",
        json={"cron": "0 * * * *", "source_kind": "manual"},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["cron"] == "0 * * * *"
    assert body["next_run_at"] is not None
    assert body["enabled"] is True


def test_invalid_cron_returns_422(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/schedules",
        json={"cron": "not a cron", "source_kind": "manual"},
    )
    assert res.status_code == 422


def test_list_schedules(client: TestClient) -> None:
    sid = _create_session(client)
    client.post(
        f"/api/v1/sessions/{sid}/schedules",
        json={"cron": "0 0 * * *", "source_kind": "manual"},
    )
    client.post(
        f"/api/v1/sessions/{sid}/schedules",
        json={"cron": "*/5 * * * *", "source_kind": "manual"},
    )
    res = client.get(f"/api/v1/sessions/{sid}/schedules")
    assert res.status_code == 200
    items = res.json()
    assert len(items) == 2


def test_patch_schedule_updates_next_run(client: TestClient) -> None:
    sid = _create_session(client)
    create = client.post(
        f"/api/v1/sessions/{sid}/schedules",
        json={"cron": "0 * * * *", "source_kind": "manual"},
    )
    sched_id = create.json()["id"]
    initial_next = create.json()["next_run_at"]
    res = client.patch(
        f"/api/v1/sessions/{sid}/schedules/{sched_id}",
        json={"cron": "0 0 * * *"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["cron"] == "0 0 * * *"
    # next_run_at recompute (peut être différent ou pas selon l'heure courante,
    # mais doit toujours être une string)
    assert body["next_run_at"] is not None
    # Au minimum on n'a pas explosé.
    assert isinstance(initial_next, str)


def test_patch_schedule_disable(client: TestClient) -> None:
    sid = _create_session(client)
    create = client.post(
        f"/api/v1/sessions/{sid}/schedules",
        json={"cron": "0 * * * *", "source_kind": "manual"},
    )
    sched_id = create.json()["id"]
    res = client.patch(
        f"/api/v1/sessions/{sid}/schedules/{sched_id}",
        json={"enabled": False},
    )
    assert res.status_code == 200
    assert res.json()["enabled"] is False


def test_delete_schedule(client: TestClient) -> None:
    sid = _create_session(client)
    create = client.post(
        f"/api/v1/sessions/{sid}/schedules",
        json={"cron": "0 * * * *"},
    )
    sched_id = create.json()["id"]
    res = client.delete(f"/api/v1/sessions/{sid}/schedules/{sched_id}")
    assert res.status_code == 204
    items = client.get(f"/api/v1/sessions/{sid}/schedules").json()
    assert items == []


def test_delete_schedule_404_unknown(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.delete(f"/api/v1/sessions/{sid}/schedules/nope")
    assert res.status_code == 404


def test_create_schedule_404_unknown_session(client: TestClient) -> None:
    bogus = "00000000-0000-0000-0000-000000000000"
    res = client.post(
        f"/api/v1/sessions/{bogus}/schedules",
        json={"cron": "0 * * * *"},
    )
    assert res.status_code == 404


def test_invalid_source_kind_returns_422(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/schedules",
        json={"cron": "0 * * * *", "source_kind": "ftp"},
    )
    assert res.status_code == 422
