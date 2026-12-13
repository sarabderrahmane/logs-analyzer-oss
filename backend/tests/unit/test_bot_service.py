"""T-B-55 — bot_service singleton + LRU cache + metrics."""

from __future__ import annotations

import pytest

from logs_analyzer.bot_verifier import VerificationResult
from logs_analyzer.services.bot_service import (
    _LRUCache,
    bot_verify_cache_hits_total,
    bot_verify_cache_misses_total,
    get_bot_service,
    reset_bot_service,
)


def _res(family: str, subtype: str = "", status: str = "not_applicable") -> VerificationResult:
    return VerificationResult(family, subtype, status)


def test_lru_cache_evicts_oldest() -> None:
    c = _LRUCache(max_size=2)
    c.put(("a", "1"), _res("googlebot", "desktop", "verified"))
    c.put(("b", "2"), _res("bingbot", "default", "verified"))
    c.put(("c", "3"), _res("human"))
    # ("a","1") doit avoir été évincé (FIFO sur put initial sans access).
    assert c.get(("a", "1")) is None
    assert c.get(("b", "2")) is not None
    assert c.get(("c", "3")) is not None


def test_lru_cache_promotes_recent() -> None:
    c = _LRUCache(max_size=2)
    c.put(("a", "1"), _res("x", "y"))
    c.put(("b", "2"), _res("x", "y"))
    c.get(("a", "1"))  # promote a
    c.put(("c", "3"), _res("x", "y"))  # should evict b
    assert c.get(("a", "1")) is not None
    assert c.get(("b", "2")) is None


def test_bot_service_singleton_caches() -> None:
    reset_bot_service()
    svc = get_bot_service()
    svc2 = get_bot_service()
    assert svc is svc2

    # 1er appel = miss, 2e = hit
    misses_before = bot_verify_cache_misses_total._value.get()

    out1 = svc.verify_cached(user_agent="Mozilla/5.0", client_ip="8.8.8.8")
    out2 = svc.verify_cached(user_agent="Mozilla/5.0", client_ip="8.8.8.8")
    assert out1 == out2
    assert (bot_verify_cache_misses_total._value.get() - misses_before) == 1.0
    # Le 2e appel a incrémenté un compteur de hit (label dépend du résultat).
    total_hits_now = sum(m._value.get() or 0 for m in bot_verify_cache_hits_total._metrics.values())
    assert total_hits_now > 0


@pytest.fixture()
def reset_singleton() -> None:
    reset_bot_service()
    yield
    reset_bot_service()


def test_human_ua_classifies_human(reset_singleton: None) -> None:
    svc = get_bot_service()
    res = svc.verify_cached(
        user_agent=(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        client_ip="1.2.3.4",
    )
    assert res.family == "human"
    assert res.verified is False
    assert res.spoofed is False
    assert res.status == "not_applicable"


def test_invalidate_drops_cache_and_verifier(reset_singleton: None) -> None:
    """T-B-55 — ``invalidate()`` doit vider le LRU **et** dropper le
    BotVerifier cached, pour que le prochain ``verify_cached`` reconstruise
    contre le store IP courant (potentiellement modifié par un refresh)."""
    svc = get_bot_service()

    # Peuple le cache avec un appel
    out1 = svc.verify_cached(user_agent="Mozilla/5.0", client_ip="1.2.3.4")
    assert svc._cache.get(("Mozilla/5.0", "1.2.3.4")) == out1
    # Force la construction du verifier
    v1 = svc.get_verifier()
    assert svc._verifier is v1

    svc.invalidate()
    assert svc._cache.get(("Mozilla/5.0", "1.2.3.4")) is None
    assert svc._verifier is None

    # Après invalidate, get_verifier() rend une NOUVELLE instance (et donc
    # peut piquer un store fraichement swappé par ip_ranges_service).
    v2 = svc.get_verifier()
    assert v2 is not v1


def test_ip_ranges_refresh_invalidates_bot_service(
    reset_singleton: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    """T-B-55 — ``ip_ranges_service.refresh_once`` doit appeler
    ``get_bot_service().invalidate()`` après le swap du store, sinon
    le verifier cached continue de pointer sur l'ancien IpRangeStore."""
    import asyncio
    from pathlib import Path

    from logs_analyzer.bot_verifier import IpRangeStore
    from logs_analyzer.services import ip_ranges_service

    svc = get_bot_service()
    # Peuple le LRU + force la construction du verifier.
    svc.verify_cached(user_agent="Mozilla/5.0", client_ip="9.9.9.9")
    _ = svc.get_verifier()
    assert svc._verifier is not None
    assert len(svc._cache) == 1

    # Stub ``fetch_ip_ranges`` pour produire un store non vide sans réseau.
    # ASYNC109 : la signature (dont ``timeout``) doit refléter la vraie
    # ``fetch_ip_ranges`` pour que le monkeypatch reste compatible.
    async def _fake_fetch(sources=None, *, timeout: float = 10.0) -> IpRangeStore:  # noqa: ASYNC109
        store = IpRangeStore()
        store.add_ranges("google", ["66.249.66.0/24"])
        return store

    monkeypatch.setattr(ip_ranges_service, "fetch_ip_ranges", _fake_fetch)
    # Cache dir isolé pour ``_save_to_cache`` (atomic os.replace) — évite
    # de toucher au cache disque réel.
    monkeypatch.setattr(
        ip_ranges_service,
        "ip_ranges_cache_dir",
        lambda: Path(tmp_path),
    )

    service = ip_ranges_service.IpRangesService(store=IpRangeStore())
    asyncio.run(service.refresh_once())

    # Le swap doit avoir eu lieu (google non vide via _fake_fetch) ; le
    # bot_service singleton doit être invalidé.
    assert service.refresh_count == 1
    assert svc._verifier is None
    assert len(svc._cache) == 0
