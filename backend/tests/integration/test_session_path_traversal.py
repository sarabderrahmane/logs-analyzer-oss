"""Tests T-B-09 : path traversal bloqué par validated_session_id.

Vise à empêcher qu'un client malicieux puisse accéder à
``data/sessions/../../etc/passwd.duckdb`` ou similaire en injectant des
caractères dans le path param. Tous les endpoints qui prennent
``session_id`` en path doivent passer par la dépendance UUID.
"""

from __future__ import annotations

import pytest


@pytest.mark.parametrize(
    "evil_id",
    [
        "../../../etc/passwd",
        "..%2F..%2Fetc%2Fpasswd",
        "..\\..\\windows\\system32",
        "not-a-uuid-at-all",
        "12345",
        "a" * 100,
        "00000000-0000-0000-0000",  # incomplet
        "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",  # caractères non hex
        "00000000_0000_0000_0000_000000000000",  # mauvais séparateur
    ],
)
def test_get_session_rejects_invalid_id(client, evil_id: str) -> None:  # type: ignore[no-untyped-def]
    resp = client.get(f"/api/sessions/{evil_id}")
    # 422 si le pattern UUID rejette ; 404 si Starlette a normalisé le path
    # (cas `../../etc/passwd` collapse en `/api/etc/passwd` qui ne match aucune route).
    # Dans les deux cas, on n'atteint jamais session_db_path() avec l'input brut.
    assert resp.status_code in (404, 422)
    # Vérification cruciale : pas de 200 (= path traversal réussi)
    assert resp.status_code != 200


@pytest.mark.parametrize(
    "evil_id",
    [
        "../../../etc/passwd",
        "..%2F..%2Fetc%2Fpasswd",
        "not-a-uuid",
    ],
)
def test_delete_session_rejects_invalid_id(client, evil_id: str) -> None:  # type: ignore[no-untyped-def]
    resp = client.delete(f"/api/sessions/{evil_id}")
    assert resp.status_code in (404, 422)


@pytest.mark.parametrize(
    "endpoint",
    [
        "/stats",
        "/bots",
        "/timeline",
        "/status-codes",
        "/waste",
        "/top-urls",
        "/frequency",
        "/ttfb",
        "/orphans",
        "/stale",
        "/by-template",
        "/mobile-first",
    ],
)
def test_analytics_endpoints_reject_invalid_id(client, endpoint: str) -> None:  # type: ignore[no-untyped-def]
    resp = client.get(f"/api/sessions/not-a-uuid{endpoint}")
    assert resp.status_code in (404, 422)
    assert resp.status_code != 200


def test_valid_uuid_reaches_handler(client) -> None:  # type: ignore[no-untyped-def]
    """Un UUID valide arrive bien au handler (404 propre, pas 422)."""
    valid = "00000000-0000-4000-8000-000000000000"
    resp = client.get(f"/api/sessions/{valid}")
    # Pas 422 → la validation a passé. 404 attendu : session inexistante.
    assert resp.status_code == 404
