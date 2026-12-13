"""Unit tests : callbacks d'erreurs de parsing pour le Log Manager."""

from __future__ import annotations

from pathlib import Path

from logs_analyzer.parsers import LogParseError, stream_parse


def _write(tmp_path: Path, text: str) -> Path:
    p = tmp_path / "logs.log"
    p.write_text(text, encoding="utf-8")
    return p


def test_on_format_callback_fires_with_detected_format(tmp_path: Path) -> None:
    """Format Apache détecté → callback appelé une fois avec 'apache_combined'."""
    text = (
        '127.0.0.1 - - [10/Apr/2026:13:55:36 +0000] "GET /a HTTP/1.1" 200 100 "-" "UA"\n'
        '127.0.0.1 - - [10/Apr/2026:13:55:37 +0000] "GET /b HTTP/1.1" 200 100 "-" "UA"\n'
    )
    detected: list[str] = []
    list(stream_parse(_write(tmp_path, text), on_format=detected.append))
    assert detected == ["apache_combined"]


def test_on_error_callback_captures_bad_lines(tmp_path: Path) -> None:
    """Lignes valides parsées + lignes corrompues → callback fire."""
    text = (
        '127.0.0.1 - - [10/Apr/2026:13:55:36 +0000] "GET /a HTTP/1.1" 200 100 "-" "UA"\n'
        "this-is-totally-broken not-a-log-line\n"
        '127.0.0.1 - - [10/Apr/2026:13:55:37 +0000] "GET /b HTTP/1.1" 200 100 "-" "UA"\n'
        'another bad line with "quotes" but no apache shape\n'
    )
    errors: list[LogParseError] = []
    hits = list(
        stream_parse(
            _write(tmp_path, text),
            on_error=errors.append,
            max_parse_failures_pct=1.0,
        )
    )
    assert len(hits) == 2
    assert len(errors) == 2
    for err in errors:
        assert err.line_number > 0
        assert err.raw_line
        assert "parse_failed" in err.reason


def test_on_error_callback_swallows_internal_exceptions(tmp_path: Path) -> None:
    """Une exception dans on_error ne casse pas le stream."""
    text = (
        "broken-line\n"
        '127.0.0.1 - - [10/Apr/2026:13:55:36 +0000] "GET /a HTTP/1.1" 200 100 "-" "UA"\n'
    )

    def boom(_err: LogParseError) -> None:
        raise RuntimeError("on_error must not break ingest")

    hits = list(
        stream_parse(
            _write(tmp_path, text),
            on_error=boom,
            max_parse_failures_pct=1.0,
        )
    )
    assert len(hits) == 1


def test_callbacks_optional_keeps_back_compat(tmp_path: Path) -> None:
    """Sans callbacks, le comportement reste identique à avant Phase D."""
    text = '127.0.0.1 - - [10/Apr/2026:13:55:36 +0000] "GET /a HTTP/1.1" 200 100 "-" "UA"\n'
    hits = list(stream_parse(_write(tmp_path, text)))
    assert len(hits) == 1
