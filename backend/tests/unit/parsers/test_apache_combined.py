"""Tests parser Apache combined (T-B-04 + T-B-05).

Couvre :
- Format combined classique
- Vhost prefix
- Response time (µs Apache `%D` vs s Nginx)
- Bytes "-"
- Quoted strings escaped
- Timezones offset (+0200, -0500, +0900)
- Timezone absente (fallback default_tz)
- Lignes corrompues (status non-int, format invalide)
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from logs_analyzer.parsers.apache_combined import (
    _parse_apache_ts,
    _parse_tz_offset,
    parse_apache_combined,
    sniff_apache_combined,
)

# ---------------------------------------------------------------------------
# Sniffer
# ---------------------------------------------------------------------------


def test_sniff_valid_combined() -> None:
    line = (
        '66.249.66.1 - - [10/Apr/2026:14:00:00 +0000] "GET /x HTTP/1.1" 200 100 "-" "Googlebot/2.1"'
    )
    assert sniff_apache_combined(line)


def test_sniff_invalid_random() -> None:
    assert not sniff_apache_combined("not a log line at all")


def test_sniff_invalid_json() -> None:
    assert not sniff_apache_combined('{"timestamp": "2026-04-10"}')


def test_sniff_empty() -> None:
    assert not sniff_apache_combined("")


# ---------------------------------------------------------------------------
# Timezone parsing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw,expected_offset_minutes",
    [
        ("+0000", 0),
        ("+0200", 120),
        ("-0500", -300),
        ("+0900", 540),
        ("+0530", 330),  # India
        ("-0930", -570),  # Marquesas
    ],
)
def test_parse_tz_offset_valid(raw: str, expected_offset_minutes: int) -> None:
    tz = _parse_tz_offset(raw)
    assert tz is not None
    assert tz.utcoffset(None) == timedelta(minutes=expected_offset_minutes)


@pytest.mark.parametrize(
    "raw",
    ["", "+02", "abcd", "+abcd", "+9999"],  # +9999 = HH=99 invalide
)
def test_parse_tz_offset_invalid(raw: str) -> None:
    assert _parse_tz_offset(raw) is None


# ---------------------------------------------------------------------------
# _parse_apache_ts
# ---------------------------------------------------------------------------


def test_parse_apache_ts_utc() -> None:
    dt = _parse_apache_ts("[10/Apr/2026:14:00:00 +0000]")
    assert dt is not None
    assert dt == datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC)
    assert dt.tzinfo == UTC


def test_parse_apache_ts_paris_offset() -> None:
    """+0200 à 14:00 → 12:00 UTC."""
    dt = _parse_apache_ts("[10/Apr/2026:14:00:00 +0200]")
    assert dt is not None
    assert dt == datetime(2026, 4, 10, 12, 0, 0, tzinfo=UTC)


def test_parse_apache_ts_us_offset() -> None:
    """-0500 à 09:00 → 14:00 UTC."""
    dt = _parse_apache_ts("[10/Apr/2026:09:00:00 -0500]")
    assert dt is not None
    assert dt == datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC)


def test_parse_apache_ts_japan_offset() -> None:
    """+0900 à 23:30 → 14:30 UTC (même jour)."""
    dt = _parse_apache_ts("[10/Apr/2026:23:30:00 +0900]")
    assert dt is not None
    assert dt == datetime(2026, 4, 10, 14, 30, 0, tzinfo=UTC)


def test_parse_apache_ts_default_tz_when_missing() -> None:
    """Sans offset dans la ligne, on applique default_tz."""
    paris = timezone(timedelta(hours=2))
    dt = _parse_apache_ts("[10/Apr/2026:14:00:00]", default_tz=paris)
    assert dt is not None
    assert dt == datetime(2026, 4, 10, 12, 0, 0, tzinfo=UTC)


def test_parse_apache_ts_invalid_month() -> None:
    assert _parse_apache_ts("[10/Xxx/2026:14:00:00 +0000]") is None


def test_parse_apache_ts_invalid_day() -> None:
    assert _parse_apache_ts("[99/Apr/2026:14:00:00 +0000]") is None


def test_parse_apache_ts_garbage() -> None:
    assert _parse_apache_ts("not a date") is None


# ---------------------------------------------------------------------------
# parse_apache_combined — happy paths
# ---------------------------------------------------------------------------


def test_parse_basic_googlebot() -> None:
    line = (
        "66.249.66.1 - - [10/Apr/2026:14:00:00 +0000] "
        '"GET /produits/x HTTP/1.1" 200 5234 "-" '
        '"Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"'
    )
    hit = parse_apache_combined(line)
    assert hit is not None
    assert hit.client_ip == "66.249.66.1"
    assert hit.method == "GET"
    assert hit.url_path == "/produits/x"
    assert hit.url_query == ""
    assert hit.status == 200
    assert hit.bytes_sent == 5234
    assert "Googlebot" in hit.user_agent
    assert hit.referer == ""
    assert hit.ts == datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC)


def test_parse_query_string_separated() -> None:
    line = (
        "1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "
        '"GET /search?q=foo&page=2 HTTP/1.1" 200 100 "-" "agent/1.0"'
    )
    hit = parse_apache_combined(line)
    assert hit is not None
    assert hit.url_path == "/search"
    assert hit.url_query == "q=foo&page=2"


def test_parse_referer_kept() -> None:
    line = (
        "1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "
        '"GET /x HTTP/1.1" 200 100 "https://google.com/search?q=y" "agent/1.0"'
    )
    hit = parse_apache_combined(line)
    assert hit is not None
    assert hit.referer == "https://google.com/search?q=y"


def test_parse_bytes_dash_becomes_zero() -> None:
    line = '1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "HEAD /x HTTP/1.1" 304 - "-" "agent/1.0"'
    hit = parse_apache_combined(line)
    assert hit is not None
    assert hit.bytes_sent == 0
    assert hit.status == 304


def test_parse_response_time_microseconds() -> None:
    """Apache %D : `123456` = 123456 µs = 123 ms."""
    line = (
        '1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "GET /x HTTP/1.1" 200 100 "-" "agent/1.0" 123456'
    )
    hit = parse_apache_combined(line)
    assert hit is not None
    assert hit.response_time_ms == 123


def test_parse_response_time_seconds_nginx() -> None:
    """Nginx $request_time : `0.250` = 250 ms."""
    line = (
        '1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "GET /x HTTP/1.1" 200 100 "-" "agent/1.0" 0.250'
    )
    hit = parse_apache_combined(line)
    assert hit is not None
    assert hit.response_time_ms == 250


def test_parse_response_time_small_microseconds_not_seconds() -> None:
    """Phase 3.2 — régression audit : `%D=500` (500 µs) donnait 500 000 ms
    avec l'ancienne heuristique magnitude. Un entier est toujours des µs."""
    line = '1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "GET /x HTTP/1.1" 200 100 "-" "agent/1.0" 500'
    hit = parse_apache_combined(line)
    assert hit is not None
    assert hit.response_time_ms == 0  # 500 µs = 0,5 ms → tronqué


def test_parse_response_time_large_decimal_stays_seconds() -> None:
    """`1200.5` décimal = secondes même au-dessus de l'ancien seuil 1000."""
    line = (
        '1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "GET /x HTTP/1.1" 200 100 "-" "agent/1.0" 2.500'
    )
    hit = parse_apache_combined(line)
    assert hit is not None
    assert hit.response_time_ms == 2500


def test_parse_response_time_forced_seconds() -> None:
    """Unité forcée `s` : un `%T=2` entier devient 2000 ms (pas 2 µs)."""
    line = '1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "GET /x HTTP/1.1" 200 100 "-" "agent/1.0" 2'
    hit = parse_apache_combined(line, response_time_unit="s")
    assert hit is not None
    assert hit.response_time_ms == 2000


def test_parse_response_time_forced_ms() -> None:
    line = '1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "GET /x HTTP/1.1" 200 100 "-" "agent/1.0" 750'
    hit = parse_apache_combined(line, response_time_unit="ms")
    assert hit is not None
    assert hit.response_time_ms == 750


def test_parse_response_time_non_numeric_rest_ignored() -> None:
    """Un trailer non numérique (X-Forwarded-For, etc.) ne casse pas la ligne."""
    line = (
        '1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "GET /x HTTP/1.1" 200 100 "-" "agent/1.0" '
        '"10.0.0.1"'
    )
    hit = parse_apache_combined(line)
    assert hit is not None
    assert hit.response_time_ms == 0


def test_parse_vhost_prefix() -> None:
    line = (
        "example.com 1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "
        '"GET /x HTTP/1.1" 200 100 "-" "agent/1.0"'
    )
    hit = parse_apache_combined(line)
    assert hit is not None
    assert hit.client_ip == "1.2.3.4"
    # T-B-54 — le vhost capturé est propagé dans ``LogHit.host``.
    assert hit.host == "example.com"


def test_parse_no_vhost_leaves_host_none() -> None:
    """Sans préfixe vhost, ``host`` reste None — backward compat."""
    line = '1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "GET /x HTTP/1.1" 200 100 "-" "agent/1.0"'
    hit = parse_apache_combined(line)
    assert hit is not None
    assert hit.host is None


def test_parse_vhost_dash_treated_as_absent() -> None:
    """Apache écrit parfois ``-`` quand le vhost n'est pas configuré ;
    on évite de polluer la colonne avec des placeholders."""
    line = '- 1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "GET /x HTTP/1.1" 200 100 "-" "agent/1.0"'
    hit = parse_apache_combined(line)
    assert hit is not None
    assert hit.host is None


def test_parse_user_agent_with_quotes_escaped() -> None:
    line = (
        "1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "
        '"GET /x HTTP/1.1" 200 100 "-" "Mozilla/5.0 \\"weird\\" UA"'
    )
    hit = parse_apache_combined(line)
    assert hit is not None
    assert "weird" in hit.user_agent


def test_parse_ipv6_client() -> None:
    line = (
        "2606:4700:4700::1111 - - [10/Apr/2026:14:00:00 +0000] "
        '"GET /x HTTP/1.1" 200 100 "-" "agent/1.0"'
    )
    hit = parse_apache_combined(line)
    assert hit is not None
    assert hit.client_ip == "2606:4700:4700::1111"


# ---------------------------------------------------------------------------
# parse_apache_combined — failures
# ---------------------------------------------------------------------------


def test_parse_garbage_returns_none() -> None:
    assert parse_apache_combined("not a log line") is None


def test_parse_status_non_numeric() -> None:
    line = '1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "GET /x HTTP/1.1" XXX 100 "-" "agent/1.0"'
    # Le regex exige `\d{3}` donc la ligne ne matche pas
    assert parse_apache_combined(line) is None


def test_parse_empty_line() -> None:
    assert parse_apache_combined("") is None


def test_parse_default_tz_propagation() -> None:
    """Lorsqu'aucun offset n'est dans la ligne, default_tz s'applique."""
    paris = timezone(timedelta(hours=2))
    line = '1.2.3.4 - - [10/Apr/2026:14:00:00] "GET /x HTTP/1.1" 200 100 "-" "agent/1.0"'
    hit = parse_apache_combined(line, default_tz=paris)
    assert hit is not None
    assert hit.ts == datetime(2026, 4, 10, 12, 0, 0, tzinfo=UTC)


def test_parse_default_tz_zoneinfo_dst() -> None:
    """Phase 3.3 — une ZoneInfo IANA applique le bon offset selon la date."""
    from zoneinfo import ZoneInfo

    paris = ZoneInfo("Europe/Paris")
    winter = '1.2.3.4 - - [15/Jan/2026:14:00:00] "GET /x HTTP/1.1" 200 100 "-" "agent/1.0"'
    summer = '1.2.3.4 - - [15/Jul/2026:14:00:00] "GET /x HTTP/1.1" 200 100 "-" "agent/1.0"'
    hit_w = parse_apache_combined(winter, default_tz=paris)
    hit_s = parse_apache_combined(summer, default_tz=paris)
    assert hit_w is not None and hit_s is not None
    assert hit_w.ts == datetime(2026, 1, 15, 13, 0, 0, tzinfo=UTC)  # CET = UTC+1
    assert hit_s.ts == datetime(2026, 7, 15, 12, 0, 0, tzinfo=UTC)  # CEST = UTC+2


def test_parse_status_304_captured() -> None:
    """EXT-2 — vérifie que 304 est bien parsé comme un int (pas filtré)."""
    line = (
        "66.249.66.1 - - [10/Apr/2026:14:00:00 +0000] "
        '"GET /cached HTTP/1.1" 304 0 "-" "Mozilla/5.0 (compatible; Googlebot/2.1)"'
    )
    hit = parse_apache_combined(line)
    assert hit is not None
    assert hit.status == 304
    assert hit.bytes_sent == 0


def test_parse_loghit_ts_is_aware() -> None:
    """Le LogHit produit n'accepte que des datetimes aware (cf. schema)."""
    line = '1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "GET /x HTTP/1.1" 200 100 "-" "agent/1.0"'
    hit = parse_apache_combined(line)
    assert hit is not None
    assert hit.ts.tzinfo is not None
