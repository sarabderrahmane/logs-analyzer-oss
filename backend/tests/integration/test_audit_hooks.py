"""T-B-15 : vérifie que les routes API émettent les events d'audit."""

from __future__ import annotations

from logs_analyzer import audit


def test_create_session_logs_event(client) -> None:  # type: ignore[no-untyped-def]
    resp = client.post(
        "/api/sessions",
        json={"label": "test-session", "site_url": "https://example.com"},
    )
    assert resp.status_code == 201
    sid = resp.json()["id"]

    rows = audit.query(action="session.create", target_id=sid)
    assert len(rows) == 1
    assert "test-session" in rows[0]["payload_json"]


def test_delete_session_logs_event(client) -> None:  # type: ignore[no-untyped-def]
    resp = client.post(
        "/api/sessions",
        json={"label": "to-delete", "site_url": "https://example.com"},
    )
    sid = resp.json()["id"]

    delete_resp = client.delete(f"/api/sessions/{sid}")
    assert delete_resp.status_code == 200

    deletes = audit.query(action="session.delete", target_id=sid)
    assert len(deletes) == 1
    assert "to-delete" in deletes[0]["payload_json"]


def test_no_audit_event_for_get(client) -> None:  # type: ignore[no-untyped-def]
    """Les GET n'émettent pas d'events (volume → cardinalité ingérable)."""
    client.get("/api/sessions")
    rows = audit.query()
    # `query()` lui-même peut retourner des events précédents — on s'assure
    # qu'aucune action `*.list` ou `*.get` n'a été enregistrée
    actions = {r["action"] for r in rows}
    assert not any(a.endswith(".list") or a.endswith(".get") for a in actions)
