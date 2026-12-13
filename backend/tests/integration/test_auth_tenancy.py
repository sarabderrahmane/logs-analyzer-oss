"""Auth DB API keys + isolation projet."""

from __future__ import annotations

import socket

from fastapi.testclient import TestClient


def _auth_client(monkeypatch, tmp_data_dir):  # type: ignore[no-untyped-def]
    from logs_analyzer import config as config_mod
    from logs_analyzer.main import create_app

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("API_KEYS", "[]")
    # JWT_SECRET requis depuis le fail-fast de create_app (audit P0.1) :
    # une instance AUTH_REQUIRED sans aucun credential refuse de booter.
    # Les tests ci-dessous n'utilisent que des clés API projet créées en
    # cours de test — le secret ne sert qu'à passer la validation boot.
    monkeypatch.setenv("JWT_SECRET", "t" * 48)
    config_mod.get_settings.cache_clear()
    return TestClient(create_app())


def _auth_sql_client(monkeypatch, tmp_data_dir):  # type: ignore[no-untyped-def]
    from logs_analyzer import config as config_mod
    from logs_analyzer.main import create_app

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("API_KEYS", "[]")
    monkeypatch.setenv("JWT_SECRET", "t" * 48)
    monkeypatch.setenv("SQL_CONSOLE_ENABLED", "true")
    config_mod.get_settings.cache_clear()
    return TestClient(create_app())


def _allow_public_dns(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    def fake_getaddrinfo(
        _host: str,
        port: int | None,
        *_args: object,
        **_kwargs: object,
    ) -> list[tuple[int, int, int, str, tuple[str, int | None]]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr(
        "logs_analyzer.services.url_safety.socket.getaddrinfo",
        fake_getaddrinfo,
    )


def _patch_crawlobserver_client(monkeypatch, calls: list[dict[str, object]]) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services.crawlobserver_client import RemoteSession

    class _Stub:
        base_url = "http://co.test/api"

        async def health(self) -> dict[str, str]:
            return {"status": "ok"}

        async def list_sessions(self, **kwargs):  # type: ignore[no-untyped-def]
            calls.append({"method": "list_sessions", **kwargs})
            return [
                RemoteSession(
                    id="remote-1",
                    status="completed",
                    project_id=str(kwargs.get("project_id") or ""),
                )
            ], 1

        async def start_crawl(self, payload):  # type: ignore[no-untyped-def]
            calls.append({"method": "start_crawl", "payload": payload})
            return {"session_id": "remote-new", "status": "started"}

    monkeypatch.setattr("logs_analyzer.api.crawlobserver.CrawlObserverClient", _Stub)


def test_project_api_key_lists_only_own_sessions(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer import metadata
    from logs_analyzer.services import tenancy

    project_a = tenancy.create_project(name="Tenant A")
    project_b = tenancy.create_project(name="Tenant B")
    session_a = metadata.create_session(
        label="a",
        site_url="https://a.example",
        project_id=project_a.id,
    )
    session_b = metadata.create_session(
        label="b",
        site_url="https://b.example",
        project_id=project_b.id,
    )
    _, raw_key = tenancy.create_api_key(project_id=project_a.id, scopes="session:read")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.get("/api/v1/sessions", headers={"X-API-Key": raw_key})
        assert res.status_code == 200, res.text
        ids = {item["id"] for item in res.json()["items"]}
        assert session_a.id in ids
        assert session_b.id not in ids


def test_project_api_key_cannot_read_other_project_session(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer import metadata
    from logs_analyzer.services import tenancy

    project_a = tenancy.create_project(name="Tenant A")
    project_b = tenancy.create_project(name="Tenant B")
    session_b = metadata.create_session(
        label="b",
        site_url="https://b.example",
        project_id=project_b.id,
    )
    _, raw_key = tenancy.create_api_key(project_id=project_a.id, scopes="session:read")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.get(f"/api/v1/sessions/{session_b.id}", headers={"X-API-Key": raw_key})
        assert res.status_code == 404


def test_project_api_key_read_scope_cannot_delete_session(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer import metadata
    from logs_analyzer.services import tenancy

    project = tenancy.create_project(name="Tenant")
    session = metadata.create_session(
        label="a",
        site_url="https://a.example",
        project_id=project.id,
    )
    _, raw_key = tenancy.create_api_key(project_id=project.id, scopes="session:read")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.delete(f"/api/v1/sessions/{session.id}", headers={"X-API-Key": raw_key})
        assert res.status_code == 403


def test_project_api_key_write_scope_can_create_session_in_own_project(
    monkeypatch,
    tmp_data_dir,
) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy

    project = tenancy.create_project(name="Tenant")
    _, raw_key = tenancy.create_api_key(project_id=project.id, scopes="session:read session:write")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.post(
            "/api/v1/sessions",
            headers={"X-API-Key": raw_key},
            json={"label": "new", "site_url": "https://new.example"},
        )
        assert res.status_code == 201, res.text
        assert res.json()["project_id"] == project.id


def test_project_api_key_cannot_create_new_project(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy

    project = tenancy.create_project(name="Tenant")
    _, raw_key = tenancy.create_api_key(project_id=project.id, scopes="project:write")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.post(
            "/api/v1/projects",
            headers={"X-API-Key": raw_key},
            json={"name": "Other Tenant"},
        )
        assert res.status_code == 403


def test_project_api_key_lists_only_own_project(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy

    project_a = tenancy.create_project(name="Tenant A")
    project_b = tenancy.create_project(name="Tenant B")
    _, raw_key = tenancy.create_api_key(project_id=project_a.id, scopes="project:read")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.get("/api/v1/projects", headers={"X-API-Key": raw_key})
        assert res.status_code == 200, res.text
        ids = {item["id"] for item in res.json()["items"]}
        assert project_a.id in ids
        assert project_b.id not in ids


def test_project_api_key_cannot_create_api_key_without_scope(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy

    project = tenancy.create_project(name="Tenant")
    _, raw_key = tenancy.create_api_key(project_id=project.id, scopes="project:read")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.post(
            f"/api/v1/projects/{project.slug}/api-keys",
            headers={"X-API-Key": raw_key},
            json={"scopes": "session:read"},
        )
        assert res.status_code == 403


def test_project_api_key_cannot_revoke_other_project_key(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy

    project_a = tenancy.create_project(name="Tenant A")
    project_b = tenancy.create_project(name="Tenant B")
    _, raw_key_a = tenancy.create_api_key(project_id=project_a.id, scopes="api_key:write")
    key_b, _ = tenancy.create_api_key(project_id=project_b.id, scopes="session:read")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.delete(f"/api/v1/api-keys/{key_b.id}", headers={"X-API-Key": raw_key_a})
        assert res.status_code == 404


def test_project_api_key_cannot_create_webhook_without_scope(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy

    project = tenancy.create_project(name="Tenant")
    _, raw_key = tenancy.create_api_key(project_id=project.id, scopes="webhook:read")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.post(
            f"/api/v1/projects/{project.slug}/webhooks",
            headers={"X-API-Key": raw_key},
            json={"url": "https://example.com/hook", "events": ["alert.fired"]},
        )
        assert res.status_code == 403


def test_project_api_key_can_create_and_list_own_webhooks(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy

    _allow_public_dns(monkeypatch)
    project = tenancy.create_project(name="Tenant")
    _, raw_key = tenancy.create_api_key(
        project_id=project.id,
        scopes="webhook:read webhook:write",
    )

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        created = client.post(
            f"/api/v1/projects/{project.slug}/webhooks",
            headers={"X-API-Key": raw_key},
            json={"url": "https://example.com/hook", "events": ["alert.fired"]},
        )
        assert created.status_code == 201, created.text
        listed = client.get(
            f"/api/v1/projects/{project.slug}/webhooks",
            headers={"X-API-Key": raw_key},
        )
        assert listed.status_code == 200, listed.text
        assert [item["id"] for item in listed.json()] == [created.json()["id"]]


def test_project_api_key_cannot_create_webhook_for_other_project(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy

    project_a = tenancy.create_project(name="Tenant A")
    project_b = tenancy.create_project(name="Tenant B")
    _, raw_key_a = tenancy.create_api_key(project_id=project_a.id, scopes="webhook:write")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.post(
            f"/api/v1/projects/{project_b.slug}/webhooks",
            headers={"X-API-Key": raw_key_a},
            json={"url": "https://example.com/hook", "events": ["alert.fired"]},
        )
        assert res.status_code == 404


def test_project_api_key_cannot_delete_other_project_webhook(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy, webhooks

    _allow_public_dns(monkeypatch)
    project_a = tenancy.create_project(name="Tenant A")
    project_b = tenancy.create_project(name="Tenant B")
    webhook_b = webhooks.create_webhook(
        project_id=project_b.id,
        url="https://example.com/hook",
        events=["alert.fired"],
    )
    _, raw_key_a = tenancy.create_api_key(project_id=project_a.id, scopes="webhook:write")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.delete(f"/api/v1/webhooks/{webhook_b.id}", headers={"X-API-Key": raw_key_a})
        assert res.status_code == 404


def test_project_api_key_cannot_create_dashboard_without_scope(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy

    project = tenancy.create_project(name="Tenant")
    _, raw_key = tenancy.create_api_key(project_id=project.id, scopes="dashboard:read")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.post(
            "/api/v1/dashboards",
            headers={"X-API-Key": raw_key},
            json={"name": "Dashboard", "layout": {"widgets": []}},
        )
        assert res.status_code == 403


def test_project_api_key_can_create_and_list_own_dashboards(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy

    project = tenancy.create_project(name="Tenant")
    _, raw_key = tenancy.create_api_key(
        project_id=project.id,
        scopes="dashboard:read dashboard:write",
    )

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        created = client.post(
            "/api/v1/dashboards",
            headers={"X-API-Key": raw_key},
            json={"name": "Dashboard", "layout": {"widgets": []}},
        )
        assert created.status_code == 201, created.text
        assert created.json()["project_id"] == project.id

        listed = client.get("/api/v1/dashboards", headers={"X-API-Key": raw_key})
        assert listed.status_code == 200, listed.text
        assert [item["id"] for item in listed.json()["items"]] == [created.json()["id"]]


def test_project_api_key_cannot_read_other_project_dashboard(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import dashboards, tenancy

    project_a = tenancy.create_project(name="Tenant A")
    project_b = tenancy.create_project(name="Tenant B")
    dashboard_b = dashboards.create_dashboard(name="B", project_id=project_b.id)
    _, raw_key_a = tenancy.create_api_key(project_id=project_a.id, scopes="dashboard:read")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.get(f"/api/v1/dashboards/{dashboard_b.id}", headers={"X-API-Key": raw_key_a})
        assert res.status_code == 404


def test_project_api_key_cannot_share_other_project_dashboard(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import dashboards, tenancy

    project_a = tenancy.create_project(name="Tenant A")
    project_b = tenancy.create_project(name="Tenant B")
    dashboard_b = dashboards.create_dashboard(name="B", project_id=project_b.id)
    _, raw_key_a = tenancy.create_api_key(project_id=project_a.id, scopes="dashboard:write")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.post(
            f"/api/v1/dashboards/{dashboard_b.id}/share",
            headers={"X-API-Key": raw_key_a},
        )
        assert res.status_code == 404


def test_project_api_key_cannot_create_alert_without_scope(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy

    project = tenancy.create_project(name="Tenant")
    _, raw_key = tenancy.create_api_key(project_id=project.id, scopes="alert:read")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.post(
            "/api/v1/alerts",
            headers={"X-API-Key": raw_key},
            json={"name": "A", "kind": "no_new_logs_h", "threshold": 0.0},
        )
        assert res.status_code == 403


def test_project_api_key_can_create_and_list_own_alerts(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy

    project = tenancy.create_project(name="Tenant")
    _, raw_key = tenancy.create_api_key(project_id=project.id, scopes="alert:read alert:write")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        created = client.post(
            "/api/v1/alerts",
            headers={"X-API-Key": raw_key},
            json={"name": "A", "kind": "no_new_logs_h", "threshold": 0.0},
        )
        assert created.status_code == 201, created.text
        assert created.json()["project_id"] == project.id

        listed = client.get("/api/v1/alerts", headers={"X-API-Key": raw_key})
        assert listed.status_code == 200, listed.text
        assert [item["id"] for item in listed.json()["items"]] == [created.json()["id"]]


def test_project_api_key_cannot_target_other_project_session_alert(
    monkeypatch, tmp_data_dir
) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer import metadata
    from logs_analyzer.services import tenancy

    project_a = tenancy.create_project(name="Tenant A")
    project_b = tenancy.create_project(name="Tenant B")
    session_b = metadata.create_session(
        label="b",
        site_url="https://b.example",
        project_id=project_b.id,
    )
    _, raw_key_a = tenancy.create_api_key(project_id=project_a.id, scopes="alert:write")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.post(
            "/api/v1/alerts",
            headers={"X-API-Key": raw_key_a},
            json={
                "name": "A",
                "kind": "no_new_logs_h",
                "threshold": 0.0,
                "target_session_id": session_b.id,
            },
        )
        assert res.status_code == 404


def test_project_api_key_cannot_read_other_project_alert(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import alerts, tenancy

    project_a = tenancy.create_project(name="Tenant A")
    project_b = tenancy.create_project(name="Tenant B")
    rule_b = alerts.create_rule(
        name="B",
        kind="no_new_logs_h",
        threshold=0.0,
        project_id=project_b.id,
    )
    _, raw_key_a = tenancy.create_api_key(project_id=project_a.id, scopes="alert:read")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.get(f"/api/v1/alerts/{rule_b.id}", headers={"X-API-Key": raw_key_a})
        assert res.status_code == 404


def test_project_api_key_cannot_evaluate_other_project_alert(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import alerts, tenancy

    project_a = tenancy.create_project(name="Tenant A")
    project_b = tenancy.create_project(name="Tenant B")
    rule_b = alerts.create_rule(
        name="B",
        kind="no_new_logs_h",
        threshold=0.0,
        project_id=project_b.id,
    )
    _, raw_key_a = tenancy.create_api_key(project_id=project_a.id, scopes="alert:write")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.post(f"/api/v1/alerts/{rule_b.id}/evaluate", headers={"X-API-Key": raw_key_a})
        assert res.status_code == 404


def test_project_api_key_cannot_execute_sql_without_scope(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer import metadata
    from logs_analyzer.services import tenancy
    from logs_analyzer.storage import init_db

    project = tenancy.create_project(name="Tenant")
    session = metadata.create_session(label="s", site_url="https://x", project_id=project.id)
    init_db(session.id)
    _, raw_key = tenancy.create_api_key(project_id=project.id, scopes="session:read")

    with _auth_sql_client(monkeypatch, tmp_data_dir) as client:
        res = client.post(
            f"/api/v1/sessions/{session.id}/sql",
            headers={"X-API-Key": raw_key},
            json={"query": "SELECT 1 AS x"},
        )
        assert res.status_code == 403


def test_project_api_key_can_execute_sql_with_scope(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer import metadata
    from logs_analyzer.services import tenancy
    from logs_analyzer.storage import init_db

    project = tenancy.create_project(name="Tenant")
    session = metadata.create_session(label="s", site_url="https://x", project_id=project.id)
    init_db(session.id)
    _, raw_key = tenancy.create_api_key(project_id=project.id, scopes="sql:read")

    with _auth_sql_client(monkeypatch, tmp_data_dir) as client:
        res = client.post(
            f"/api/v1/sessions/{session.id}/sql",
            headers={"X-API-Key": raw_key},
            json={"query": "SELECT 1 AS x"},
        )
        assert res.status_code == 200, res.text
        assert res.json()["rows"] == [[1]]


def test_project_api_key_cannot_execute_other_project_sql(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer import metadata
    from logs_analyzer.services import tenancy
    from logs_analyzer.storage import init_db

    project_a = tenancy.create_project(name="Tenant A")
    project_b = tenancy.create_project(name="Tenant B")
    session_b = metadata.create_session(
        label="b",
        site_url="https://b.example",
        project_id=project_b.id,
    )
    init_db(session_b.id)
    _, raw_key_a = tenancy.create_api_key(project_id=project_a.id, scopes="sql:read")

    with _auth_sql_client(monkeypatch, tmp_data_dir) as client:
        res = client.post(
            f"/api/v1/sessions/{session_b.id}/sql",
            headers={"X-API-Key": raw_key_a},
            json={"query": "SELECT 1 AS x"},
        )
        assert res.status_code == 404


def test_project_api_key_cannot_list_remote_crawls_without_scope(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy

    calls: list[dict[str, object]] = []
    _patch_crawlobserver_client(monkeypatch, calls)
    project = tenancy.create_project(name="Tenant")
    _, raw_key = tenancy.create_api_key(project_id=project.id, scopes="session:read")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.get(
            "/api/v1/crawlobserver/remote/sessions",
            headers={"X-API-Key": raw_key},
        )
        assert res.status_code == 403
    assert calls == []


def test_project_api_key_lists_only_own_remote_crawls(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy

    calls: list[dict[str, object]] = []
    _patch_crawlobserver_client(monkeypatch, calls)
    project = tenancy.create_project(name="Tenant")
    _, raw_key = tenancy.create_api_key(project_id=project.id, scopes="crawlobserver:read")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.get(
            "/api/v1/crawlobserver/remote/sessions",
            headers={"X-API-Key": raw_key},
        )
        assert res.status_code == 200, res.text
        assert res.json()["items"][0]["project_id"] == project.id
    assert calls[0]["project_id"] == project.id


def test_project_api_key_cannot_list_other_project_remote_crawls(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy

    calls: list[dict[str, object]] = []
    _patch_crawlobserver_client(monkeypatch, calls)
    project_a = tenancy.create_project(name="Tenant A")
    project_b = tenancy.create_project(name="Tenant B")
    _, raw_key_a = tenancy.create_api_key(
        project_id=project_a.id,
        scopes="crawlobserver:read",
    )

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.get(
            f"/api/v1/crawlobserver/remote/sessions?project_id={project_b.id}",
            headers={"X-API-Key": raw_key_a},
        )
        assert res.status_code == 404
    assert calls == []


def test_project_api_key_starts_remote_crawl_in_own_project(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy

    _allow_public_dns(monkeypatch)
    calls: list[dict[str, object]] = []
    _patch_crawlobserver_client(monkeypatch, calls)
    project = tenancy.create_project(name="Tenant")
    _, raw_key = tenancy.create_api_key(project_id=project.id, scopes="crawlobserver:write")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.post(
            "/api/v1/crawlobserver/remote/crawl",
            headers={"X-API-Key": raw_key},
            json={"seeds": ["https://example.com"], "project_id": project.id},
        )
        assert res.status_code == 201, res.text
        assert res.json()["session_id"] == "remote-new"
    assert calls[0]["payload"]["project_id"] == project.id


def test_project_api_key_remote_crawl_rejects_private_seed(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer.services import tenancy

    calls: list[dict[str, object]] = []
    _patch_crawlobserver_client(monkeypatch, calls)
    project = tenancy.create_project(name="Tenant")
    _, raw_key = tenancy.create_api_key(project_id=project.id, scopes="crawlobserver:write")

    with _auth_client(monkeypatch, tmp_data_dir) as client:
        res = client.post(
            "/api/v1/crawlobserver/remote/crawl",
            headers={"X-API-Key": raw_key},
            json={"seeds": ["http://127.0.0.1/admin"]},
        )
        assert res.status_code == 422
    assert calls == []
