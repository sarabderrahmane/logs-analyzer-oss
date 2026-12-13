"""T-B-18 — pagination Page[T] + tri whitelisté.

Couvre :
- Forme `{items, total, page, per_page, pages, has_next, has_prev}`
- page>1 paginate correctement (offset SQL)
- sort=field:dir whitelisté → 200
- sort=invalid_field → 422 / validation_error
- per_page > 200 → 422 (déjà couvert par test_validators_bounds, mais
  on le re-teste ici dans le contexte Page[T])
"""

from __future__ import annotations

from fastapi.testclient import TestClient


def _create_n_sessions(client: TestClient, n: int) -> None:
    for i in range(n):
        res = client.post(
            "/api/sessions",
            json={"label": f"s{i:02d}", "site_url": f"https://x{i}.fr"},
        )
        assert res.status_code == 201


def test_sessions_list_returns_page_shape(client: TestClient) -> None:
    _create_n_sessions(client, 3)
    res = client.get("/api/sessions?per_page=10")
    assert res.status_code == 200
    body = res.json()
    # Forme attendue
    assert {
        "items",
        "total",
        "page",
        "per_page",
        "pages",
        "has_next",
        "has_prev",
    } <= set(body.keys())
    assert body["total"] == 3
    assert body["page"] == 1
    assert body["per_page"] == 10
    assert body["pages"] == 1
    assert body["has_next"] is False
    assert body["has_prev"] is False
    assert len(body["items"]) == 3


def test_sessions_list_paginates_correctly(client: TestClient) -> None:
    _create_n_sessions(client, 5)
    p1 = client.get("/api/sessions?per_page=2&page=1").json()
    p2 = client.get("/api/sessions?per_page=2&page=2").json()
    p3 = client.get("/api/sessions?per_page=2&page=3").json()
    assert p1["total"] == 5
    assert p1["pages"] == 3
    assert len(p1["items"]) == 2
    assert len(p2["items"]) == 2
    assert len(p3["items"]) == 1
    # has_next / has_prev
    assert p1["has_next"] is True and p1["has_prev"] is False
    assert p2["has_next"] is True and p2["has_prev"] is True
    assert p3["has_next"] is False and p3["has_prev"] is True
    # Pas de chevauchement
    ids = (
        {i["id"] for i in p1["items"]}
        | {i["id"] for i in p2["items"]}
        | {i["id"] for i in p3["items"]}
    )
    assert len(ids) == 5


def test_sessions_list_accepts_whitelisted_sort(client: TestClient) -> None:
    _create_n_sessions(client, 2)
    for sort in ("created_at:desc", "created_at:asc", "label", "label:asc"):
        res = client.get(f"/api/sessions?sort={sort}")
        assert res.status_code == 200, f"sort={sort} → {res.status_code}"


def test_sessions_list_rejects_non_whitelisted_sort(client: TestClient) -> None:
    res = client.get("/api/sessions?sort=password")
    assert res.status_code == 422
    body = res.json()
    assert body["code"] == "validation_error"
    # Le message ou detail mentionne `password` non autorisé
    blob = (body.get("message") or "") + str(body.get("detail") or "")
    assert "password" in blob


def test_sessions_list_rejects_invalid_sort_direction(client: TestClient) -> None:
    res = client.get("/api/sessions?sort=created_at:fastest")
    assert res.status_code == 422


def test_sessions_list_rejects_per_page_above_200(client: TestClient) -> None:
    res = client.get("/api/sessions?per_page=500")
    assert res.status_code == 422


def test_jobs_list_returns_page_shape(client: TestClient) -> None:
    res = client.get("/api/jobs")
    assert res.status_code == 200
    body = res.json()
    assert "items" in body and "total" in body
    assert body["page"] == 1
    assert body["per_page"] == 50
