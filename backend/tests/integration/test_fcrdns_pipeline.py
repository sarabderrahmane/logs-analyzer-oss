"""T-B-08 / Phase 3.1 — Tests d'intégration FCrDNS dans le pipeline d'ingestion.

Le pipeline réel fait des lookups DNS — on monkeypatche
`fcrdns_check_detailed` pour avoir des résultats déterministes.

Phase 3.1 : le résultat est tri-valué (verified / spoofed / inconclusive).
Un timeout DNS reste ``inconclusive`` et ne bascule plus en ``spoofed``.

NB : les IPs de seed doivent être *publiques* (ex. 93.184.216.x) — les
TEST-NET (192.0.2.x...) sont ``is_private`` en Python 3.12, donc
``verify_sync`` les classe ``inconclusive/private_or_internal_ip`` et le
post-insert FCrDNS les ignore volontairement (un reverse DNS public sur
une IP privée ne prouve rien).
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from logs_analyzer import ingester as ingester_mod
from logs_analyzer.bot_verifier import BotVerifier
from logs_analyzer.schema import LogHit
from logs_analyzer.storage import init_db, insert_hits, session_db_connection


def _seed_session(sid: str, hits: list[LogHit]) -> None:
    """Insère directement des hits avec verify_sync pour préparer la DB."""
    init_db(sid)

    # Wrap : applique verify_sync pour positionner bot_family/verification
    # comme le fait l'ingester avant la phase 2 FCrDNS.
    from logs_analyzer.bot_verifier import IpRangeStore

    verifier = BotVerifier(ip_store=IpRangeStore())
    enriched = []
    for h in hits:
        res = verifier.verify_sync(user_agent=h.user_agent, client_ip=h.client_ip)
        h.bot_family = res.family
        h.bot_subtype = res.subtype
        h.bot_verified = res.verified
        h.bot_spoofed = res.spoofed
        h.bot_verification = res.status
        h.bot_verification_reason = res.reason
        h.bot_verification_source = res.source
        enriched.append(h)
    insert_hits(sid, enriched)


@pytest.fixture()
def claude_hits() -> list[LogHit]:
    base = datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC)
    return [
        LogHit(
            ts=base,
            url_path=f"/page-{i}",
            status=200,
            client_ip="93.184.216.10",
            user_agent="Mozilla/5.0 (compatible; ClaudeBot/1.0; +claudebot@anthropic.com)",
        )
        for i in range(5)
    ] + [
        LogHit(
            ts=base,
            url_path="/spoofed",
            status=200,
            client_ip="93.184.216.99",
            user_agent="Mozilla/5.0 (compatible; ClaudeBot/1.0; +claudebot@anthropic.com)",
        ),
    ]


async def test_fcrdns_marks_real_claudebot_verified(
    tmp_data_dir: Path,
    session_factory,  # type: ignore[no-untyped-def]
    claude_hits: list[LogHit],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ClaudeBot avec IP qui passe FCrDNS → verified ; l'autre → spoofed."""
    sid = session_factory()
    _seed_session(sid, claude_hits)

    async def fake_fcrdns(ip: str, expected_domains: set[str]) -> tuple[str, str]:
        # 93.184.216.10 = IP "officielle Anthropic" stub ; .99 = spoof avéré
        if ip == "93.184.216.10":
            return ("verified", "fcrdns_ok")
        return ("spoofed", "ptr_domain_mismatch")

    monkeypatch.setattr(ingester_mod, "fcrdns_check_detailed", fake_fcrdns)

    stats = await ingester_mod._fcrdns_post_insert(sid)
    # 2 paires distinctes (93.184.216.10/claudebot, 93.184.216.99/claudebot)
    assert stats["lookups_done"] == 2
    assert stats["families_processed"] == 1

    with session_db_connection(sid, read_only=True) as conn:
        verified_rows = conn.execute(
            "SELECT COUNT(*) FROM log_hits WHERE bot_verification = 'verified'"
        ).fetchone()
        spoofed_rows = conn.execute(
            "SELECT COUNT(*) FROM log_hits WHERE bot_verification = 'spoofed'"
        ).fetchone()
        # Les booléens dérivés restent cohérents pour les agrégations legacy.
        verified_bool = conn.execute(
            "SELECT COUNT(*) FROM log_hits WHERE bot_verified = TRUE"
        ).fetchone()
        sources = conn.execute(
            "SELECT DISTINCT bot_verification_source FROM log_hits WHERE bot_verified = TRUE"
        ).fetchall()

    # 5 hits depuis la "vraie" IP → verified
    assert verified_rows[0] == 5
    assert verified_bool[0] == 5
    # 1 hit depuis l'IP spoof → spoofed
    assert spoofed_rows[0] == 1
    assert sources == [("fcrdns",)]


async def test_fcrdns_skips_googlebot_already_verified(
    tmp_data_dir: Path,
    session_factory,  # type: ignore[no-untyped-def]
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Googlebot vérifié par IP range → pas de lookup FCrDNS."""
    sid = session_factory()
    base = datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC)

    # Inject store avec range Googlebot officielle
    from logs_analyzer.services.ip_ranges_service import get_service

    service = get_service()
    service.store.add_ranges("google", ["66.249.66.0/24"])

    hits = [
        LogHit(
            ts=base,
            url_path="/x",
            status=200,
            client_ip="66.249.66.1",
            user_agent="Mozilla/5.0 (compatible; Googlebot/2.1)",
        ),
    ]
    _seed_session(sid, hits)

    fcrdns_calls: list[str] = []

    async def tracking_fcrdns(ip: str, expected_domains: set[str]) -> tuple[str, str]:
        fcrdns_calls.append(ip)
        return ("verified", "fcrdns_ok")

    monkeypatch.setattr(ingester_mod, "fcrdns_check_detailed", tracking_fcrdns)

    stats = await ingester_mod._fcrdns_post_insert(sid)
    # Googlebot 66.249.66.1 a déjà bot_verification='verified' → pas de FCrDNS
    assert stats["lookups_done"] == 0
    assert fcrdns_calls == []


async def test_fcrdns_skips_private_ips(
    tmp_data_dir: Path,
    session_factory,  # type: ignore[no-untyped-def]
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Phase 3.1 — un ClaudeBot vu depuis une IP privée (reverse-proxy
    interne) reste ``inconclusive/private_or_internal_ip`` : le post-insert
    FCrDNS ne tente pas de reverse DNS dessus (il échouerait en nxdomain et
    marquait spoofed à tort — régression bug #1)."""
    sid = session_factory()
    base = datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC)
    hits = [
        LogHit(
            ts=base,
            url_path="/x",
            status=200,
            client_ip="172.18.0.5",
            user_agent="Mozilla/5.0 (compatible; ClaudeBot/1.0)",
        ),
    ]
    _seed_session(sid, hits)

    fcrdns_calls: list[str] = []

    async def tracking(ip: str, expected_domains: set[str]) -> tuple[str, str]:
        fcrdns_calls.append(ip)
        return ("spoofed", "ptr_record_missing")

    monkeypatch.setattr(ingester_mod, "fcrdns_check_detailed", tracking)

    stats = await ingester_mod._fcrdns_post_insert(sid)
    assert stats["lookups_done"] == 0
    assert fcrdns_calls == []

    with session_db_connection(sid, read_only=True) as conn:
        row = conn.execute(
            "SELECT bot_verification, bot_verification_reason FROM log_hits"
        ).fetchone()
    assert row == ("inconclusive", "private_or_internal_ip")


async def test_fcrdns_caps_lookups(
    tmp_data_dir: Path,
    session_factory,  # type: ignore[no-untyped-def]
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Si distinct (ip, family) > cap, on tronque + log warning."""
    monkeypatch.setenv("FCRDNS_MAX_LOOKUPS_PER_SESSION", "3")
    from logs_analyzer import config as config_mod

    config_mod.get_settings.cache_clear()

    sid = session_factory()
    base = datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC)
    hits = [
        LogHit(
            ts=base,
            url_path=f"/page-{i}",
            status=200,
            client_ip=f"93.184.216.{i + 10}",  # 10 IPs publiques distinctes
            user_agent="Mozilla/5.0 (compatible; ClaudeBot/1.0)",
        )
        for i in range(10)
    ]
    _seed_session(sid, hits)

    async def fake_fcrdns(ip: str, expected_domains: set[str]) -> tuple[str, str]:
        return ("spoofed", "ptr_domain_mismatch")

    monkeypatch.setattr(ingester_mod, "fcrdns_check_detailed", fake_fcrdns)

    stats = await ingester_mod._fcrdns_post_insert(sid)
    assert stats["lookups_done"] == 3
    assert stats["capped"] == 7


async def test_fcrdns_no_eligible_pairs_short_circuits(
    tmp_data_dir: Path,
    session_factory,  # type: ignore[no-untyped-def]
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Aucun bot éligible → 0 lookup, retour rapide."""
    sid = session_factory()
    base = datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC)
    hits = [
        LogHit(
            ts=base,
            url_path="/x",
            status=200,
            client_ip="93.184.216.5",
            user_agent="Mozilla/5.0 (Windows NT 10.0) Chrome/130.0",
        ),
    ]
    _seed_session(sid, hits)

    fcrdns_calls: list[str] = []

    async def tracking(ip: str, expected_domains: set[str]) -> tuple[str, str]:
        fcrdns_calls.append(ip)
        return ("spoofed", "ptr_record_missing")

    monkeypatch.setattr(ingester_mod, "fcrdns_check_detailed", tracking)

    stats = await ingester_mod._fcrdns_post_insert(sid)
    assert stats["lookups_done"] == 0
    assert fcrdns_calls == []


async def test_fcrdns_timeout_stays_inconclusive(
    tmp_data_dir: Path,
    session_factory,  # type: ignore[no-untyped-def]
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Phase 3.1 (audit P1) — un timeout FCrDNS produit ``inconclusive``
    avec la raison ``dns_timeout``, plus jamais ``spoofed``."""
    sid = session_factory()
    base = datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC)
    hits = [
        LogHit(
            ts=base,
            url_path="/x",
            status=200,
            client_ip="93.184.216.10",
            user_agent="Mozilla/5.0 (compatible; Bingbot/2.0)",
        ),
    ]
    _seed_session(sid, hits)

    async def slow_fcrdns(ip: str, expected_domains: set[str]) -> tuple[str, str]:
        import asyncio

        await asyncio.sleep(10)  # Forcera le timeout
        return ("verified", "fcrdns_ok")

    monkeypatch.setenv("FCRDNS_TIMEOUT_S", "0.05")
    from logs_analyzer import config as config_mod

    config_mod.get_settings.cache_clear()
    monkeypatch.setattr(ingester_mod, "fcrdns_check_detailed", slow_fcrdns)

    stats = await ingester_mod._fcrdns_post_insert(sid)
    assert stats["lookups_done"] == 1

    with session_db_connection(sid, read_only=True) as conn:
        spoofed = conn.execute("SELECT COUNT(*) FROM log_hits WHERE bot_spoofed = TRUE").fetchone()
        row = conn.execute(
            "SELECT bot_verification, bot_verification_reason, bot_verification_source "
            "FROM log_hits"
        ).fetchone()
    assert spoofed[0] == 0
    assert row == ("inconclusive", "dns_timeout", "fcrdns")
