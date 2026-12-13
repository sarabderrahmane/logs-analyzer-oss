"""Tests parser JSON lines (T-B-04 + T-B-05).

Couvre :
- ISO 8601 (Z et offset)
- Cloudflare PascalCase (EdgeStartTimestamp, ClientIP, etc.)
- Caddy / Nginx JSON
- Epoch s / ms / ns
- Timestamp naïf (sans tz) → fallback default_tz
- Champ status non-int / manquant
- Méthode upper-case forcée
- Referer "-" → ""
- Lignes corrompues
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from logs_analyzer.parsers.json_lines import (
    _parse_ts,
    parse_json_line,
    sniff_json_line,
)

# ---------------------------------------------------------------------------
# Sniffer
# ---------------------------------------------------------------------------


def test_sniff_valid_object() -> None:
    assert sniff_json_line('{"timestamp":"2026-04-10T14:00:00Z","status":200}')


def test_sniff_invalid_array() -> None:
    assert not sniff_json_line("[1,2,3]")


def test_sniff_invalid_apache() -> None:
    assert not sniff_json_line('1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "GET /"')


def test_sniff_empty() -> None:
    assert not sniff_json_line("")


def test_sniff_malformed_json() -> None:
    assert not sniff_json_line('{"key":}')


# ---------------------------------------------------------------------------
# _parse_ts
# ---------------------------------------------------------------------------


def test_parse_ts_iso_z() -> None:
    dt = _parse_ts("2026-04-10T14:00:00Z")
    assert dt == datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC)


def test_parse_ts_iso_offset() -> None:
    """+02:00 à 14:00 → 12:00 UTC."""
    dt = _parse_ts("2026-04-10T14:00:00+02:00")
    assert dt == datetime(2026, 4, 10, 12, 0, 0, tzinfo=UTC)


def test_parse_ts_naive_fallback_to_utc() -> None:
    """Sans Z ni offset, default_tz UTC s'applique."""
    dt = _parse_ts("2026-04-10T14:00:00")
    assert dt is not None
    assert dt.tzinfo is not None
    assert dt == datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC)


def test_parse_ts_naive_with_paris_default() -> None:
    paris = timezone(timedelta(hours=2))
    dt = _parse_ts("2026-04-10T14:00:00", default_tz=paris)
    assert dt is not None
    assert dt == datetime(2026, 4, 10, 12, 0, 0, tzinfo=UTC)


def test_parse_ts_epoch_seconds() -> None:
    # Epoch correspondant au 2026-04-10T14:00:00Z
    epoch = datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC).timestamp()
    dt = _parse_ts(epoch)
    assert dt is not None
    assert dt.tzinfo == UTC


def test_parse_ts_epoch_milliseconds() -> None:
    epoch = datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC).timestamp()
    dt = _parse_ts(epoch * 1000)
    assert dt is not None
    assert dt.year == 2026
    assert dt.tzinfo == UTC


def test_parse_ts_epoch_nanoseconds() -> None:
    epoch_ns = int(datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC).timestamp() * 1e9)
    dt = _parse_ts(epoch_ns)
    assert dt is not None
    assert dt.year == 2026


def test_parse_ts_cloudflare_nanosec_string() -> None:
    """Cloudflare Logpush émet des timestamps avec 9 chiffres de précision."""
    dt = _parse_ts("2026-04-27T12:34:56.123456789Z")
    assert dt is not None
    assert dt.tzinfo == UTC


def test_parse_ts_none() -> None:
    assert _parse_ts(None) is None


def test_parse_ts_garbage_string() -> None:
    assert _parse_ts("not a date") is None


# ---------------------------------------------------------------------------
# parse_json_line — happy paths
# ---------------------------------------------------------------------------


def test_parse_caddy_format() -> None:
    line = (
        '{"timestamp":"2026-04-10T14:00:00Z","method":"GET",'
        '"uri":"/produits/x","status":200,"bytes":5234,'
        '"client_ip":"66.249.66.1","user_agent":"Googlebot/2.1",'
        '"referer":"-","response_time_ms":120}'
    )
    hit = parse_json_line(line)
    assert hit is not None
    assert hit.method == "GET"
    assert hit.url_path == "/produits/x"
    assert hit.status == 200
    assert hit.bytes_sent == 5234
    assert hit.client_ip == "66.249.66.1"
    assert hit.referer == ""  # "-" → ""
    assert hit.response_time_ms == 120


def test_parse_cloudflare_pascal_case() -> None:
    line = (
        '{"EdgeStartTimestamp":"2026-04-10T14:00:00Z",'
        '"ClientRequestMethod":"GET","ClientRequestURI":"/produits/x",'
        '"EdgeResponseStatus":200,"EdgeResponseBytes":5234,'
        '"ClientIP":"66.249.66.1","ClientRequestUserAgent":"Googlebot/2.1",'
        '"ClientRequestReferer":""}'
    )
    hit = parse_json_line(line)
    assert hit is not None
    assert hit.client_ip == "66.249.66.1"
    assert hit.url_path == "/produits/x"
    assert hit.status == 200


def test_parse_cloudflare_response_time_ns() -> None:
    """OriginResponseTime est en nanosecondes."""
    line = (
        '{"EdgeStartTimestamp":"2026-04-10T14:00:00Z",'
        '"ClientRequestMethod":"GET","ClientRequestURI":"/x",'
        '"EdgeResponseStatus":200,"EdgeResponseBytes":100,'
        '"ClientIP":"1.2.3.4","ClientRequestUserAgent":"agent",'
        '"OriginResponseTime":250000000}'  # 250ms en ns
    )
    hit = parse_json_line(line)
    assert hit is not None
    assert hit.response_time_ms == 250


def test_parse_method_uppercased() -> None:
    line = (
        '{"timestamp":"2026-04-10T14:00:00Z","method":"get",'
        '"uri":"/x","status":200,"client_ip":"1.2.3.4","user_agent":"a"}'
    )
    hit = parse_json_line(line)
    assert hit is not None
    assert hit.method == "GET"


def test_parse_query_split() -> None:
    line = (
        '{"timestamp":"2026-04-10T14:00:00Z","method":"GET",'
        '"uri":"/search?q=foo","status":200,"client_ip":"1.2.3.4",'
        '"user_agent":"a"}'
    )
    hit = parse_json_line(line)
    assert hit is not None
    assert hit.url_path == "/search"
    assert hit.url_query == "q=foo"


# ---------------------------------------------------------------------------
# parse_json_line — failures
# ---------------------------------------------------------------------------


def test_parse_malformed_json() -> None:
    assert parse_json_line('{"timestamp": "x"') is None


def test_parse_empty_line() -> None:
    assert parse_json_line("") is None


def test_parse_array_root() -> None:
    """JSON valide mais pas un objet."""
    assert parse_json_line("[1,2,3]") is None


def test_parse_missing_timestamp() -> None:
    assert parse_json_line('{"method":"GET","status":200}') is None


def test_parse_status_non_numeric_returns_none() -> None:
    line = (
        '{"timestamp":"2026-04-10T14:00:00Z","method":"GET",'
        '"uri":"/x","status":"abc","client_ip":"1.2.3.4","user_agent":"a"}'
    )
    assert parse_json_line(line) is None


def test_parse_bytes_missing_defaults_to_zero() -> None:
    line = (
        '{"timestamp":"2026-04-10T14:00:00Z","method":"GET",'
        '"uri":"/x","status":200,"client_ip":"1.2.3.4","user_agent":"a"}'
    )
    hit = parse_json_line(line)
    assert hit is not None
    assert hit.bytes_sent == 0


@pytest.mark.parametrize(
    "missing_field",
    ["method", "uri", "client_ip", "user_agent"],
)
def test_parse_missing_optional_fields_uses_defaults(missing_field: str) -> None:
    """Les champs optionnels manquants ne cassent pas le parsing."""
    base = {
        "timestamp": "2026-04-10T14:00:00Z",
        "method": "GET",
        "uri": "/x",
        "status": 200,
        "client_ip": "1.2.3.4",
        "user_agent": "a",
    }
    base.pop(missing_field)
    import json

    hit = parse_json_line(json.dumps(base))
    assert hit is not None
    assert hit.ts.tzinfo is not None


# ---------------------------------------------------------------------------
# T-B-54 — host / vhost extraction
# ---------------------------------------------------------------------------


def test_parse_host_from_cloudflare_logpush() -> None:
    """Cloudflare Logpush expose ``ClientRequestHost`` — on le propage
    dans ``LogHit.host`` pour pouvoir filtrer ?host= ensuite."""
    line = (
        '{"EdgeStartTimestamp":"2026-04-10T14:00:00Z",'
        '"ClientRequestMethod":"GET","ClientRequestURI":"/x",'
        '"EdgeResponseStatus":200,"ClientIP":"1.2.3.4",'
        '"ClientRequestHost":"shop.example.com"}'
    )
    hit = parse_json_line(line)
    assert hit is not None
    assert hit.host == "shop.example.com"


def test_parse_host_from_nginx_server_name() -> None:
    """Nginx JSON sortant via ``log_format ... '$server_name'`` ou Caddy
    avec ``host`` → même colonne ``LogHit.host``."""
    line = (
        '{"timestamp":"2026-04-10T14:00:00Z","method":"GET","uri":"/x",'
        '"status":200,"client_ip":"1.2.3.4","server_name":"api.example.com"}'
    )
    hit = parse_json_line(line)
    assert hit is not None
    assert hit.host == "api.example.com"


def test_parse_host_absent_leaves_none() -> None:
    """Si le format ne porte pas de host (Caddy minimal), on reste à None."""
    line = (
        '{"timestamp":"2026-04-10T14:00:00Z","method":"GET","uri":"/x",'
        '"status":200,"client_ip":"1.2.3.4"}'
    )
    hit = parse_json_line(line)
    assert hit is not None
    assert hit.host is None


def test_parse_host_dash_treated_as_absent() -> None:
    """``"host":"-"`` est un placeholder, pas une vraie valeur."""
    line = (
        '{"timestamp":"2026-04-10T14:00:00Z","method":"GET","uri":"/x",'
        '"status":200,"client_ip":"1.2.3.4","host":"-"}'
    )
    hit = parse_json_line(line)
    assert hit is not None
    assert hit.host is None
