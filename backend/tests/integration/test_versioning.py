"""T-B-17 — Tests `/api/v1` + alias `/api` legacy avec Sunset.

Vérifie :
- Toute route métier répond sur les deux préfixes
- Réponses identiques entre /api/v1 et /api
- Header `Deprecation: true` + `Sunset` + `Link` sur /api (legacy)
- Header `Deprecation` ABSENT sur /api/v1
- Health/info ne portent jamais Sunset (jamais préfixés)
- /openapi.json expose les deux variantes (test léger : présence des
  deux paths pour /sessions)
"""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_v1_and_legacy_both_work_for_sessions_list(client: TestClient) -> None:
    res_v1 = client.get("/api/v1/sessions")
    res_legacy = client.get("/api/sessions")
    assert res_v1.status_code == 200
    assert res_legacy.status_code == 200
    # Identique en contenu
    assert res_v1.json() == res_legacy.json()


def test_legacy_carries_deprecation_headers(client: TestClient) -> None:
    res = client.get("/api/sessions")
    assert res.headers.get("Deprecation") == "true"
    assert "Sunset" in res.headers
    link = res.headers.get("Link", "")
    assert 'rel="successor-version"' in link
    assert "/api/v1/sessions" in link


def test_v1_does_not_carry_deprecation(client: TestClient) -> None:
    res = client.get("/api/v1/sessions")
    assert res.status_code == 200
    assert "Deprecation" not in res.headers
    assert "Sunset" not in res.headers


def test_health_is_never_deprecated(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert "Deprecation" not in res.headers


def test_openapi_lists_both_paths_for_sessions(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    paths = spec["paths"]
    assert "/api/v1/sessions" in paths
    assert "/api/sessions" in paths


def test_v1_session_create_returns_201(client: TestClient) -> None:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://x"},
    )
    assert res.status_code == 201
    assert "Deprecation" not in res.headers


def test_legacy_session_not_found_still_uses_error_response(client: TestClient) -> None:
    res = client.get("/api/sessions/00000000-0000-0000-0000-000000000000")
    assert res.status_code == 404
    body = res.json()
    assert body["code"] == "session_not_found"
    # Et le header Deprecation est posé même sur les erreurs
    assert res.headers.get("Deprecation") == "true"
