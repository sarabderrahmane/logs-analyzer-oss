"""Bug #1 (2026-05-25) + Phase 3.1 — ``BotVerifier.verify_sync`` ne doit pas
marquer ``spoofed`` quand le ``client_ip`` est RFC1918 / loopback / link-local.

Contexte : sur un dataset client réel (nginx derrière reverse-proxy
interne, 2 563 hits Googlebot UA, IPs ``172.18.0.x``), la branche
"family ∈ {googlebot, ...} sans match IP range" mettait spoofed=True →
faux signaux dans le spoof radar + les KPIs ``SUM(CASE WHEN bot_spoofed)``.

Phase 3.1 (audit P1) : ``verify_sync`` retourne désormais un
:class:`VerificationResult` tri-valué — ces cas deviennent
``inconclusive`` avec une raison explicite, et un store IP vide ne vaut
plus condamnation (``ip_ranges_unavailable``).
"""

from __future__ import annotations

import pytest

from logs_analyzer.bot_verifier import BotVerifier, IpRangeStore, _is_internal_ip


@pytest.fixture
def verifier() -> BotVerifier:
    """Verifier avec un store IP vide (aucune range publiée chargée).
    On exerce uniquement la logique UA + IP private."""
    return BotVerifier(ip_store=IpRangeStore())


@pytest.fixture
def verifier_with_google_ranges() -> BotVerifier:
    """Verifier avec les ranges Google chargées (66.249.66.0/24)."""
    store = IpRangeStore()
    store.add_ranges("google", ["66.249.66.0/24"])
    return BotVerifier(ip_store=store)


@pytest.mark.parametrize(
    "ip",
    [
        "172.18.0.5",  # docker bridge default
        "10.0.0.1",  # RFC1918 (corporate VPC)
        "192.168.1.42",  # RFC1918 (home LAN / dev)
        "127.0.0.1",  # loopback
        "169.254.1.1",  # link-local (cloud metadata, autoconf)
        "::1",  # IPv6 loopback
        "fe80::1",  # IPv6 link-local
        "fd00::1",  # IPv6 unique-local
    ],
)
def test_googlebot_with_internal_ip_not_marked_spoofed(verifier: BotVerifier, ip: str) -> None:
    """Acceptance bug #1 : UA Googlebot derrière un proxy interne
    → classifié googlebot mais ``inconclusive`` (source inconnue)."""
    res = verifier.verify_sync(
        user_agent=("Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"),
        client_ip=ip,
    )
    assert res.family == "googlebot"
    assert res.subtype == "desktop"
    assert res.verified is False
    assert res.spoofed is False, f"Internal IP {ip} should not be flagged as spoofing"
    assert res.status == "inconclusive"
    assert res.reason == "private_or_internal_ip"


def test_googlebot_public_ip_with_empty_store_is_inconclusive(
    verifier: BotVerifier,
) -> None:
    """Phase 3.1 — store IP vide (offline, fetch échoué) : impossible de
    trancher. Avant, 100% des Googlebot étaient marqués spoofed dès que
    les ranges n'étaient pas chargées."""
    res = verifier.verify_sync(
        user_agent="Mozilla/5.0 (compatible; Googlebot/2.1)",
        client_ip="1.1.1.1",
    )
    assert res.family == "googlebot"
    assert res.status == "inconclusive"
    assert res.reason == "ip_ranges_unavailable"
    assert res.spoofed is False


def test_googlebot_public_ip_outside_loaded_ranges_marked_spoofed(
    verifier_with_google_ranges: BotVerifier,
) -> None:
    """Régression : les ranges Google sont chargées et l'IP n'y figure pas
    → spoof avéré. On utilise ``1.1.1.1`` (Cloudflare DNS) : clairement
    publique, hors 66.249.66.0/24. Note : éviter les TEST-NET (192.0.2.x,
    198.51.100.x, 203.0.113.x) — Python 3.12 les flag ``is_private``
    via iana-ipv4-special-registry."""
    res = verifier_with_google_ranges.verify_sync(
        user_agent="Mozilla/5.0 (compatible; Googlebot/2.1)",
        client_ip="1.1.1.1",
    )
    assert res.family == "googlebot"
    assert res.verified is False
    assert res.spoofed is True
    assert res.status == "spoofed"
    assert res.reason == "ip_not_in_published_ranges"
    assert res.source == "ip_range"


def test_googlebot_ip_in_range_verified(verifier_with_google_ranges: BotVerifier) -> None:
    res = verifier_with_google_ranges.verify_sync(
        user_agent="Mozilla/5.0 (compatible; Googlebot/2.1)",
        client_ip="66.249.66.1",
    )
    assert res.status == "verified"
    assert res.reason == "ip_in_official_range"
    assert res.source == "ip_range"
    assert res.verified is True


def test_claimed_bingbot_from_google_ip_marked_spoofed(
    verifier_with_google_ranges: BotVerifier,
) -> None:
    """IP d'un opérateur connu (Google) mais UA d'un autre bot → usurpation."""
    res = verifier_with_google_ranges.verify_sync(
        user_agent="Mozilla/5.0 (compatible; bingbot/2.0)",
        client_ip="66.249.66.1",
    )
    assert res.status == "spoofed"
    assert res.reason == "ip_operator_mismatch"


def test_human_ua_unchanged_for_internal_ip(verifier: BotVerifier) -> None:
    """Sanity : un UA humain reste ``not_applicable`` même sur IP interne
    (l'optimisation ne fuit pas sur les non-bots)."""
    res = verifier.verify_sync(
        user_agent="Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 Chrome/120.0",
        client_ip="172.18.0.5",
    )
    assert res.family == "human"
    assert res.verified is False
    assert res.spoofed is False
    assert res.status == "not_applicable"


def test_unknown_ua_unchanged_for_internal_ip(verifier: BotVerifier) -> None:
    res = verifier.verify_sync(
        user_agent="my-custom-script/1.0",
        client_ip="172.18.0.5",
    )
    assert res.family == "unknown"
    assert res.status == "not_applicable"


def test_bytespider_public_ip_pending_fcrdns(verifier: BotVerifier) -> None:
    """Bytespider ne publie pas de CIDR : seul FCrDNS (async) peut trancher
    → ``inconclusive/fcrdns_pending`` en vérification sync."""
    res = verifier.verify_sync(
        user_agent="Mozilla/5.0 (compatible; Bytespider; spider-feedback@bytedance.com)",
        client_ip="93.184.216.34",
    )
    assert res.family == "bytespider"
    assert res.verified is False
    assert res.spoofed is False
    assert res.status == "inconclusive"
    assert res.reason == "fcrdns_pending"


@pytest.mark.parametrize(
    ("ip", "expected"),
    [
        ("172.18.0.5", True),
        ("10.0.0.1", True),
        ("192.168.1.42", True),
        ("127.0.0.1", True),
        ("169.254.1.1", True),
        ("::1", True),
        ("fe80::1", True),
        ("fd00::1", True),
        ("8.8.8.8", False),  # Google DNS, public
        ("1.1.1.1", False),  # Cloudflare DNS, public
        ("66.249.66.1", False),  # Googlebot real range
        ("not-an-ip", False),  # ValueError → False
        ("", False),  # empty → False (caller still handles)
    ],
)
def test_is_internal_ip(ip: str, expected: bool) -> None:
    assert _is_internal_ip(ip) is expected
