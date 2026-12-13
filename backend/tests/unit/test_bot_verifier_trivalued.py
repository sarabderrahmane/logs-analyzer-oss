"""Phase 3.1 (audit P1) — FCrDNS tri-valué dans ``bot_verifier``.

Un timeout / une erreur réseau DNS produit ``inconclusive`` ; seuls des
signaux définitifs (PTR absent, domaine étranger, forward mismatch)
produisent ``spoofed``.
"""

from __future__ import annotations

import pytest

from logs_analyzer import bot_verifier as bv
from logs_analyzer.bot_verifier import BotVerifier, IpRangeStore, fcrdns_check_detailed

_DOMAINS = {"search.msn.com"}


def _patch_dns(
    monkeypatch: pytest.MonkeyPatch,
    *,
    reverse: tuple[str | None, str],
    forward: set[str] | None = None,
) -> None:
    async def fake_reverse(ip: str, *, timeout: float = 3.0) -> tuple[str | None, str]:  # noqa: ASYNC109
        return reverse

    async def fake_forward(host: str, *, timeout: float = 3.0) -> set[str]:  # noqa: ASYNC109
        return forward or set()

    monkeypatch.setattr(bv, "reverse_dns_detailed", fake_reverse)
    monkeypatch.setattr(bv, "forward_dns", fake_forward)


async def test_fcrdns_ok_verified(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_dns(
        monkeypatch,
        reverse=("msnbot-1-2-3-4.search.msn.com", ""),
        forward={"1.2.3.4"},
    )
    assert await fcrdns_check_detailed("1.2.3.4", _DOMAINS) == ("verified", "fcrdns_ok")


async def test_fcrdns_nxdomain_spoofed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pas de PTR : l'opérateur en garantit un → usurpation avérée."""
    _patch_dns(monkeypatch, reverse=(None, "nxdomain"))
    assert await fcrdns_check_detailed("1.2.3.4", _DOMAINS) == ("spoofed", "ptr_record_missing")


@pytest.mark.parametrize("err", ["timeout", "dns_error"])
async def test_fcrdns_infra_error_inconclusive(monkeypatch: pytest.MonkeyPatch, err: str) -> None:
    """Audit P1 — un problème réseau/résolveur ne vaut pas condamnation."""
    _patch_dns(monkeypatch, reverse=(None, err))
    status, reason = await fcrdns_check_detailed("1.2.3.4", _DOMAINS)
    assert status == "inconclusive"
    assert reason == f"reverse_dns_{err}"


async def test_fcrdns_wrong_domain_spoofed(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_dns(monkeypatch, reverse=("evil.example.com", ""), forward={"1.2.3.4"})
    assert await fcrdns_check_detailed("1.2.3.4", _DOMAINS) == ("spoofed", "ptr_domain_mismatch")


async def test_fcrdns_forward_mismatch_spoofed(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_dns(
        monkeypatch,
        reverse=("msnbot-1-2-3-4.search.msn.com", ""),
        forward={"9.9.9.9"},
    )
    assert await fcrdns_check_detailed("1.2.3.4", _DOMAINS) == ("spoofed", "forward_ip_mismatch")


async def test_fcrdns_forward_empty_inconclusive(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_dns(monkeypatch, reverse=("msnbot-1-2-3-4.search.msn.com", ""), forward=set())
    status, reason = await fcrdns_check_detailed("1.2.3.4", _DOMAINS)
    assert status == "inconclusive"
    assert reason == "forward_dns_failed"


async def test_verify_async_timeout_not_spoofed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Bout-en-bout : un Bingbot dont le reverse DNS timeout reste
    ``inconclusive`` via ``verify_async`` — plus jamais spoofed."""
    _patch_dns(monkeypatch, reverse=(None, "timeout"))
    verifier = BotVerifier(ip_store=IpRangeStore())
    res = await verifier.verify_async(
        user_agent="Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
        client_ip="40.77.167.10",
    )
    assert res.family == "bingbot"
    assert res.status == "inconclusive"
    assert res.reason == "reverse_dns_timeout"
    assert res.source == "fcrdns"
    assert res.spoofed is False
