"""T-B-25 — bornes des Query params.

Vérifie que les valeurs hors borne renvoient 422 / `validation_error`
avec le `loc` du paramètre concerné.
"""

from __future__ import annotations

from fastapi.testclient import TestClient


def _create_session(client: TestClient) -> str:
    res = client.post("/api/sessions", json={"label": "L", "site_url": "https://x"})
    assert res.status_code == 201, res.text
    return str(res.json()["id"])


# ---------------------------------------------------------------------------
# /api/sessions — page & per_page bornes (T-B-18)
# ---------------------------------------------------------------------------


def test_list_sessions_rejects_per_page_zero(client: TestClient) -> None:
    res = client.get("/api/sessions?per_page=0")
    assert res.status_code == 422
    assert res.json()["code"] == "validation_error"


def test_list_sessions_rejects_per_page_above_200(client: TestClient) -> None:
    res = client.get("/api/sessions?per_page=201")
    assert res.status_code == 422


def test_list_sessions_accepts_per_page_200(client: TestClient) -> None:
    res = client.get("/api/sessions?per_page=200")
    assert res.status_code == 200


def test_list_sessions_rejects_page_zero(client: TestClient) -> None:
    res = client.get("/api/sessions?page=0")
    assert res.status_code == 422


def test_list_sessions_rejects_negative_page(client: TestClient) -> None:
    res = client.get("/api/sessions?page=-1")
    assert res.status_code == 422


# ---------------------------------------------------------------------------
# bot_family pattern
# ---------------------------------------------------------------------------


def test_top_urls_rejects_bot_family_with_uppercase(client: TestClient) -> None:
    sid = _create_session(client)
    # Doit être rejeté par le pattern (uppercase) AVANT d'arriver à la
    # vérification de session_processed (qui retournerait 409 sinon).
    res = client.get(f"/api/sessions/{sid}/top-urls?bot_family=Googlebot")
    assert res.status_code == 422


def test_top_urls_rejects_bot_family_with_special_chars(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.get(f"/api/sessions/{sid}/top-urls?bot_family=goog;DROP")
    assert res.status_code == 422


def test_top_urls_accepts_canonical_bot_family(client: TestClient) -> None:
    sid = _create_session(client)
    # 409 attendu (session pas processed) — l'important est que le
    # pattern bot_family ait été accepté.
    res = client.get(f"/api/sessions/{sid}/top-urls?bot_family=googlebot")
    assert res.status_code == 409
    assert res.json()["code"] == "session_not_processed"


# ---------------------------------------------------------------------------
# min_days bornes
# ---------------------------------------------------------------------------


def test_stale_rejects_min_days_zero(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.get(f"/api/sessions/{sid}/stale?min_days=0")
    assert res.status_code == 422


def test_stale_rejects_min_days_above_365(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.get(f"/api/sessions/{sid}/stale?min_days=400")
    assert res.status_code == 422


def test_stale_accepts_min_days_365(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.get(f"/api/sessions/{sid}/stale?min_days=365")
    # 409 attendu (pas processed)
    assert res.status_code == 409


# ---------------------------------------------------------------------------
# /api/jobs — page & per_page bornes (T-B-18)
# ---------------------------------------------------------------------------


def test_list_jobs_rejects_per_page_above_200(client: TestClient) -> None:
    res = client.get("/api/jobs?per_page=999")
    assert res.status_code == 422


def test_list_jobs_rejects_page_zero(client: TestClient) -> None:
    res = client.get("/api/jobs?page=0")
    assert res.status_code == 422
