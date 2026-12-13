"""T-B-11 — tests rate limiting + auth API key."""

from __future__ import annotations

import pytest

from logs_analyzer.middleware import rate_limit


@pytest.fixture(autouse=True)
def _reset_state(tmp_data_dir):  # type: ignore[no-untyped-def]
    """Repart d'un store vide pour chaque test."""
    rate_limit.reset_state()
    yield
    rate_limit.reset_state()


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


def test_auth_disabled_by_default(client) -> None:  # type: ignore[no-untyped-def]
    """En mode dev (auth_required=False), pas besoin de header."""
    resp = client.get("/api/sessions")
    assert resp.status_code == 200


def test_auth_missing_key_when_required(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from fastapi.testclient import TestClient

    from logs_analyzer import config as config_mod
    from logs_analyzer.main import create_app

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("API_KEYS", '["secret-key-1"]')
    config_mod.get_settings.cache_clear()

    with TestClient(create_app()) as c:
        resp = c.get("/api/sessions")
        assert resp.status_code == 401
        assert "missing" in resp.json()["detail"].lower()


def test_auth_invalid_key_when_required(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from fastapi.testclient import TestClient

    from logs_analyzer import config as config_mod
    from logs_analyzer.main import create_app

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("API_KEYS", '["secret-key-1"]')
    config_mod.get_settings.cache_clear()

    with TestClient(create_app()) as c:
        resp = c.get("/api/sessions", headers={"X-API-Key": "wrong"})
        assert resp.status_code == 403


def test_auth_valid_key_passes(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from fastapi.testclient import TestClient

    from logs_analyzer import config as config_mod
    from logs_analyzer.main import create_app

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("API_KEYS", '["secret-key-1"]')
    config_mod.get_settings.cache_clear()

    with TestClient(create_app()) as c:
        resp = c.get("/api/sessions", headers={"X-API-Key": "secret-key-1"})
        assert resp.status_code == 200


def test_auth_health_always_public(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from fastapi.testclient import TestClient

    from logs_analyzer import config as config_mod
    from logs_analyzer.main import create_app

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("API_KEYS", '["secret-key-1"]')
    config_mod.get_settings.cache_clear()

    with TestClient(create_app()) as c:
        resp = c.get("/health")
        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# Rate limit
# ---------------------------------------------------------------------------


def test_rate_limit_disabled_by_default_in_tests(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from fastapi.testclient import TestClient

    from logs_analyzer import config as config_mod
    from logs_analyzer.main import create_app

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    config_mod.get_settings.cache_clear()

    with TestClient(create_app()) as c:
        for _ in range(100):
            resp = c.get("/api/sessions")
            assert resp.status_code == 200


def test_rate_limit_read_blocks_after_quota(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from fastapi.testclient import TestClient

    from logs_analyzer import config as config_mod
    from logs_analyzer.main import create_app

    # Quota minuscule pour le test
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_READ_PER_MINUTE", "3")
    config_mod.get_settings.cache_clear()

    with TestClient(create_app()) as c:
        # 3 premiers OK
        for _ in range(3):
            assert c.get("/api/sessions").status_code == 200
        # 4e doit être 429
        resp = c.get("/api/sessions")
        assert resp.status_code == 429
        assert resp.headers.get("Retry-After") is not None


def test_rate_limit_per_category_independent(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    """Le quota read et write sont des buckets séparés."""
    from fastapi.testclient import TestClient

    from logs_analyzer import config as config_mod
    from logs_analyzer.main import create_app

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_READ_PER_MINUTE", "1")
    monkeypatch.setenv("RATE_LIMIT_WRITE_PER_MINUTE", "10")
    config_mod.get_settings.cache_clear()

    with TestClient(create_app()) as c:
        c.get("/api/sessions")  # consomme 1 read
        # 2e read → 429
        assert c.get("/api/sessions").status_code == 429
        # write n'est pas affecté
        resp = c.post(
            "/api/sessions",
            json={"label": "x", "site_url": "https://example.com"},
        )
        assert resp.status_code == 201


def test_classify_resumable_chunks_use_dedicated_bucket(tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    """Bug « chunk 429 » : les PUT du protocole résumable étaient classés
    ``write`` (30/min) — un fichier de 723 Mo = ~90 chunks → 429 en plein
    vol. Le protocole /uploads a désormais son bucket dédié."""
    classify = rate_limit._classify
    assert classify("/api/v1/sessions/s1/uploads", "POST") == "upload_chunk"
    assert classify("/api/v1/sessions/s1/uploads/u1", "PUT") == "upload_chunk"
    assert classify("/api/v1/sessions/s1/uploads/u1/complete", "POST") == "upload_chunk"
    assert classify("/api/v1/sessions/s1/uploads/u1", "DELETE") == "upload_chunk"
    # La sonde de reprise GET reste read ; l'upload legacy mono-requête
    # garde son bucket serré.
    assert classify("/api/v1/sessions/s1/uploads/u1", "GET") == "read"
    assert classify("/api/v1/sessions/s1/upload", "POST") == "upload"
    assert rate_limit._capacity("upload_chunk") >= 100


# ---------------------------------------------------------------------------
# Phase 3.4 — résolution IP cliente (proxies de confiance)
# ---------------------------------------------------------------------------


def _scope(peer: str, xff: str | None = None) -> dict:
    headers = []
    if xff is not None:
        headers.append((b"x-forwarded-for", xff.encode("latin-1")))
    return {"type": "http", "client": (peer, 12345), "headers": headers}


def test_client_ip_untrusted_peer_ignores_xff(tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    """Un client direct qui forge X-Forwarded-For garde son IP réelle."""
    ip = rate_limit._client_ip(_scope("203.0.113.7", xff="1.2.3.4"))
    assert ip == "203.0.113.7"


def test_client_ip_trusted_proxy_takes_rightmost_untrusted(tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    """Derrière un proxy trusted qui appende la vraie IP, un XFF forgé par
    le client (hop le plus à gauche) ne permet pas de choisir son bucket."""
    ip = rate_limit._client_ip(_scope("172.18.0.2", xff="1.2.3.4, 203.0.113.7"))
    assert ip == "203.0.113.7"


def test_client_ip_trusted_proxy_no_xff_keeps_peer(tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    ip = rate_limit._client_ip(_scope("172.18.0.2"))
    assert ip == "172.18.0.2"


def test_client_ip_all_trusted_chain_keeps_leftmost(tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    """Trafic 100% interne : on garde l'origine de la chaîne."""
    ip = rate_limit._client_ip(_scope("172.18.0.2", xff="10.0.0.5, 192.168.1.9"))
    assert ip == "10.0.0.5"


def test_client_ip_empty_trusted_list_ignores_xff(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    """TRUSTED_PROXIES=[] → XFF jamais honoré, même depuis une IP privée."""
    from logs_analyzer import config as config_mod

    monkeypatch.setenv("TRUSTED_PROXIES", "[]")
    config_mod.get_settings.cache_clear()
    rate_limit.reset_state()
    ip = rate_limit._client_ip(_scope("172.18.0.2", xff="1.2.3.4"))
    assert ip == "172.18.0.2"


# ---------------------------------------------------------------------------
# Phase 3.4 — backend Redis distribué
# ---------------------------------------------------------------------------


def test_rate_limit_redis_shared_across_workers(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    """Le compteur Redis est partagé : vider le bucket mémoire (simulacre
    d'un autre worker gunicorn) ne réinitialise pas le quota."""
    from fakeredis import FakeAsyncRedis
    from fastapi.testclient import TestClient

    from logs_analyzer import config as config_mod
    from logs_analyzer.main import create_app

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_READ_PER_MINUTE", "3")
    config_mod.get_settings.cache_clear()

    fake = FakeAsyncRedis()
    monkeypatch.setattr(rate_limit, "_get_redis", lambda: fake)

    with TestClient(create_app()) as c:
        for _ in range(3):
            assert c.get("/api/sessions").status_code == 200
        # "Changement de worker" : le state mémoire disparaît, Redis non.
        with rate_limit._STATE.lock:
            rate_limit._STATE.buckets.clear()
        resp = c.get("/api/sessions")
        assert resp.status_code == 429
        assert int(resp.headers["Retry-After"]) >= 1


def test_rate_limit_redis_down_falls_back_to_memory(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    """Redis injoignable → fail-open vers le bucket mémoire, l'API répond."""
    from fastapi.testclient import TestClient

    from logs_analyzer import config as config_mod
    from logs_analyzer.main import create_app

    class _DeadRedis:
        async def incr(self, key):  # type: ignore[no-untyped-def]
            from redis.exceptions import ConnectionError as RedisConnectionError

            raise RedisConnectionError("redis down")

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_READ_PER_MINUTE", "2")
    config_mod.get_settings.cache_clear()
    monkeypatch.setattr(rate_limit, "_get_redis", lambda: _DeadRedis())

    with TestClient(create_app()) as c:
        # Le bucket mémoire prend le relai et applique quand même le quota.
        assert c.get("/api/sessions").status_code == 200
        assert c.get("/api/sessions").status_code == 200
        assert c.get("/api/sessions").status_code == 429
