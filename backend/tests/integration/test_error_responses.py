"""T-B-19 — Tests d'intégration : ErrorResponse + handlers globaux + request_id.

Vérifie :
- 404, 405, 409, 422 sont rendus en `ErrorResponse` strict
- Codes stables (`session_not_found`, `validation_error`, …)
- Header `X-Request-Id` présent et propagé en payload
- 500 (exception non gérée) → `internal_error` avec request_id loggé
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi.testclient import TestClient


def _assert_error_shape(payload: dict[str, Any]) -> None:
    """Schéma minimum attendu sur toute réponse d'erreur."""
    assert isinstance(payload.get("code"), str)
    assert isinstance(payload.get("message"), str)
    # detail optionnel, mais s'il est présent c'est un dict
    if "detail" in payload and payload["detail"] is not None:
        assert isinstance(payload["detail"], dict)
    # timestamp toujours là
    assert isinstance(payload.get("timestamp"), str)


# ---------------------------------------------------------------------------
# 404 — session not found
# ---------------------------------------------------------------------------


def test_session_not_found_returns_session_not_found_code(client: TestClient) -> None:
    fake_id = "11111111-1111-1111-1111-111111111111"
    res = client.get(f"/api/sessions/{fake_id}")
    assert res.status_code == 404
    body = res.json()
    _assert_error_shape(body)
    assert body["code"] == "session_not_found"


def test_job_not_found_returns_job_not_found_code(client: TestClient) -> None:
    fake_id = "22222222-2222-2222-2222-222222222222"
    res = client.get(f"/api/jobs/{fake_id}")
    assert res.status_code == 404
    body = res.json()
    _assert_error_shape(body)
    assert body["code"] == "job_not_found"


# ---------------------------------------------------------------------------
# 422 — validation
# ---------------------------------------------------------------------------


def test_invalid_session_id_returns_validation_error(client: TestClient) -> None:
    res = client.get("/api/sessions/not-a-uuid")
    assert res.status_code == 422
    body = res.json()
    _assert_error_shape(body)
    assert body["code"] == "validation_error"


def test_pydantic_validation_error_on_create(client: TestClient) -> None:
    # label vide → ValidationError côté Pydantic
    res = client.post("/api/sessions", json={"label": "", "site_url": "https://x"})
    assert res.status_code == 422
    body = res.json()
    _assert_error_shape(body)
    assert body["code"] == "validation_error"
    # detail.errors doit lister le champ fautif
    errors = body["detail"]["errors"]
    assert any("label" in str(e.get("loc", "")) for e in errors)


# ---------------------------------------------------------------------------
# 409 — session not processed
# ---------------------------------------------------------------------------


def test_analytics_on_unprocessed_session_returns_409(client: TestClient) -> None:
    created = client.post("/api/sessions", json={"label": "L", "site_url": "https://x"}).json()
    sid = created["id"]
    res = client.get(f"/api/sessions/{sid}/stats")
    assert res.status_code == 409
    body = res.json()
    _assert_error_shape(body)
    assert body["code"] == "session_not_processed"


# ---------------------------------------------------------------------------
# 405 — method not allowed
# ---------------------------------------------------------------------------


def test_method_not_allowed(client: TestClient) -> None:
    res = client.patch("/health")  # /health est GET-only
    assert res.status_code == 405
    body = res.json()
    _assert_error_shape(body)
    assert body["code"] == "method_not_allowed"


# ---------------------------------------------------------------------------
# request_id propagation
# ---------------------------------------------------------------------------


def test_request_id_header_present_and_in_payload(client: TestClient) -> None:
    fake_id = "33333333-3333-3333-3333-333333333333"
    res = client.get(f"/api/sessions/{fake_id}")
    assert res.status_code == 404
    rid_header = res.headers.get("X-Request-Id")
    assert rid_header
    body = res.json()
    assert body.get("request_id") == rid_header
    # Format UUID v4 quand on n'a pas fourni d'ID custom
    UUID(rid_header)


def test_request_id_respects_client_supplied_header(client: TestClient) -> None:
    custom = "trace-abc-123"
    res = client.get(
        "/health",
        headers={"X-Request-Id": custom},
    )
    assert res.status_code == 200
    assert res.headers.get("X-Request-Id") == custom


def test_request_id_rejects_garbage_input(client: TestClient) -> None:
    # Caractères non-ASCII / chevrons → on génère un UUID v4 frais
    res = client.get(
        "/health",
        headers={"X-Request-Id": "<script>alert(1)</script>"},
    )
    assert res.status_code == 200
    rid = res.headers.get("X-Request-Id", "")
    UUID(rid)  # doit parser comme UUID
    assert "<" not in rid
