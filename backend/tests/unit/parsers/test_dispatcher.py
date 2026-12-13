"""Tests dispatcher (T-B-04) : auto-détection format + stream parse + tz.

Couvre :
- detect_format : Apache, JSON, mix sous seuil = UNKNOWN
- stream_parse sur les fixtures livrées
- gzip ouverture
- Encodage Latin-1 / errors=replace
- Fichier vide → ValueError
- Threshold de taux d'échec
- default_tz résolu depuis settings
"""

from __future__ import annotations

import gzip
from pathlib import Path

import pytest

from logs_analyzer.parsers.dispatcher import (
    LogFormat,
    _resolve_default_tz,
    detect_format,
    stream_parse,
)

# ---------------------------------------------------------------------------
# detect_format
# ---------------------------------------------------------------------------


def test_detect_apache_majority() -> None:
    sample = [
        '1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "GET /a HTTP/1.1" 200 100 "-" "ua"',
        '1.2.3.4 - - [10/Apr/2026:14:00:01 +0000] "GET /b HTTP/1.1" 200 100 "-" "ua"',
        '1.2.3.4 - - [10/Apr/2026:14:00:02 +0000] "GET /c HTTP/1.1" 200 100 "-" "ua"',
    ]
    assert detect_format(sample) == LogFormat.APACHE_COMBINED


def test_detect_json_majority() -> None:
    sample = [
        '{"timestamp":"2026-04-10T14:00:00Z","method":"GET","uri":"/a","status":200,"client_ip":"1.2.3.4","user_agent":"ua"}',
        '{"timestamp":"2026-04-10T14:00:01Z","method":"GET","uri":"/b","status":200,"client_ip":"1.2.3.4","user_agent":"ua"}',
        '{"timestamp":"2026-04-10T14:00:02Z","method":"GET","uri":"/c","status":200,"client_ip":"1.2.3.4","user_agent":"ua"}',
    ]
    assert detect_format(sample) == LogFormat.JSON_LINES


def test_detect_unknown_for_random_lines() -> None:
    sample = ["random text", "more random", "still nothing"]
    assert detect_format(sample) == LogFormat.UNKNOWN


def test_detect_empty_returns_unknown() -> None:
    assert detect_format([]) == LogFormat.UNKNOWN


# ---------------------------------------------------------------------------
# stream_parse — fichiers réels
# ---------------------------------------------------------------------------


def test_stream_parse_apache_fixture(logs_fixtures_dir: Path) -> None:
    fixture = logs_fixtures_dir / "apache_combined_sample.log"
    hits = list(stream_parse(fixture))
    assert len(hits) == 10
    # Tous les hits doivent avoir un ts aware
    assert all(h.ts.tzinfo is not None for h in hits)
    # Vérifier qu'on a bien parsé les bots IA
    uas = [h.user_agent for h in hits]
    assert any("Googlebot" in u for u in uas)
    assert any("GPTBot" in u for u in uas)
    assert any("ClaudeBot" in u for u in uas)


def test_stream_parse_json_fixture(logs_fixtures_dir: Path) -> None:
    fixture = logs_fixtures_dir / "json_lines_sample.log"
    hits = list(stream_parse(fixture))
    assert len(hits) == 5
    assert all(h.ts.tzinfo is not None for h in hits)


def test_stream_parse_cloudflare_fixture(logs_fixtures_dir: Path) -> None:
    fixture = logs_fixtures_dir / "cloudflare_sample.log"
    hits = list(stream_parse(fixture))
    assert len(hits) == 2
    assert hits[0].client_ip == "66.249.66.1"


def test_stream_parse_apache_with_tz(logs_fixtures_dir: Path) -> None:
    """Vérifie la conversion UTC sur 4 timezones distinctes."""
    fixture = logs_fixtures_dir / "apache_with_tz.log"
    hits = list(stream_parse(fixture))
    assert len(hits) == 4
    # Toutes les lignes pointent vers le même instant UTC : 12:00:00
    for h in hits:
        assert h.ts.hour == 12
        assert h.ts.minute == 0


def test_stream_parse_unknown_format_raises(tmp_path: Path) -> None:
    f = tmp_path / "bad.log"
    f.write_text("garbage line 1\ngarbage line 2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Format de logs non reconnu"):
        list(stream_parse(f))


def test_stream_parse_empty_file_raises(tmp_path: Path) -> None:
    f = tmp_path / "empty.log"
    f.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="Format de logs non reconnu"):
        list(stream_parse(f))


def test_stream_parse_gzip_apache(tmp_path: Path, logs_fixtures_dir: Path) -> None:
    """Round-trip gzip : compresse une fixture, parse, compare."""
    src = logs_fixtures_dir / "apache_combined_sample.log"
    gz = tmp_path / "apache.log.gz"
    with open(src, "rb") as fin, gzip.open(gz, "wb") as fout:
        fout.write(fin.read())
    hits = list(stream_parse(gz))
    assert len(hits) == 10


def test_stream_parse_high_failure_rate_raises(tmp_path: Path) -> None:
    """Si trop de lignes corrompues, on lève ValueError."""
    f = tmp_path / "broken.log"
    valid = '1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "GET /x HTTP/1.1" 200 100 "-" "ua"'
    # 1 valide + 9 corrompues = 90% failure rate (mais format détecté Apache via la valide)
    # Attention : le sniffer demande une majorité absolue → on pousse 5 valides + 5 cassées
    lines = [valid] * 5 + ["1.2.3.4 corrupted line"] * 5
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Taux d'échec"):
        list(stream_parse(f, max_parse_failures_pct=0.1))


# ---------------------------------------------------------------------------
# default_log_timezone resolution
# ---------------------------------------------------------------------------


def test_resolve_default_tz_utc(tmp_data_dir: Path) -> None:
    from datetime import UTC

    assert _resolve_default_tz() is UTC


def test_resolve_default_tz_paris(tmp_data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from logs_analyzer import config as config_mod

    monkeypatch.setenv("DEFAULT_LOG_TIMEZONE", "+02:00")
    config_mod.get_settings.cache_clear()
    tz = _resolve_default_tz()
    assert tz.utcoffset(None).total_seconds() == 2 * 3600


def test_resolve_default_tz_iana(tmp_data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Phase 3.3 — les noms IANA sont résolus via zoneinfo (DST inclus)."""
    from zoneinfo import ZoneInfo

    from logs_analyzer import config as config_mod

    monkeypatch.setenv("DEFAULT_LOG_TIMEZONE", "Europe/Paris")
    config_mod.get_settings.cache_clear()
    tz = _resolve_default_tz()
    assert isinstance(tz, ZoneInfo)
    assert tz.key == "Europe/Paris"


def test_resolve_default_tz_invalid_falls_back_to_utc(
    tmp_data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import UTC

    from logs_analyzer import config as config_mod

    monkeypatch.setenv("DEFAULT_LOG_TIMEZONE", "Mars/Olympus_Mons")
    config_mod.get_settings.cache_clear()
    assert _resolve_default_tz() is UTC


def test_stream_parse_iana_tz_applies_dst(
    tmp_path: Path, tmp_data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Phase 3.3 — Europe/Paris : UTC+1 en janvier, UTC+2 en juillet.

    Deux lignes Apache sans offset, même heure murale 14:00. Avec une zone
    IANA, l'écart UTC doit refléter le DST de la *date de la ligne* — un
    offset fixe aurait donné la même heure UTC pour les deux.
    """
    from logs_analyzer import config as config_mod

    monkeypatch.setenv("DEFAULT_LOG_TIMEZONE", "Europe/Paris")
    config_mod.get_settings.cache_clear()
    f = tmp_path / "dst.log"
    f.write_text(
        '1.2.3.4 - - [15/Jan/2026:14:00:00] "GET /a HTTP/1.1" 200 100 "-" "ua"\n'
        '1.2.3.4 - - [15/Jul/2026:14:00:00] "GET /b HTTP/1.1" 200 100 "-" "ua"\n',
        encoding="utf-8",
    )
    hits = list(stream_parse(f))
    assert len(hits) == 2
    assert hits[0].ts.hour == 13  # hiver : 14:00 CET → 13:00 UTC
    assert hits[1].ts.hour == 12  # été : 14:00 CEST → 12:00 UTC


def test_stream_parse_response_time_unit_from_settings(
    tmp_path: Path, tmp_data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Phase 3.2 — APACHE_RESPONSE_TIME_UNIT=s force l'interprétation %T."""
    from logs_analyzer import config as config_mod

    monkeypatch.setenv("APACHE_RESPONSE_TIME_UNIT", "s")
    config_mod.get_settings.cache_clear()
    f = tmp_path / "t.log"
    f.write_text(
        '1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "GET /x HTTP/1.1" 200 100 "-" "ua" 2\n',
        encoding="utf-8",
    )
    hits = list(stream_parse(f))
    assert len(hits) == 1
    assert hits[0].response_time_ms == 2000
