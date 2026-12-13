"""Phase 5.2 étape 1 — POST /ingest/preview (socle backend du wizard)."""

from __future__ import annotations

import gzip
from pathlib import Path

from fastapi.testclient import TestClient

_APACHE_US = (
    '1.2.3.4 - - [10/Apr/2026:14:00:00 +0200] "GET /a HTTP/1.1" 200 100 "-" "ua" 123456\n'
    '1.2.3.4 - - [10/Apr/2026:15:00:00 +0200] "GET /b?x=1 HTTP/1.1" 404 50 "-" "ua" 2500\n'
    "garbage line that will not parse\n"
)

_APACHE_NAIVE_S = (
    '1.2.3.4 - - [10/Apr/2026:14:00:00] "GET /a HTTP/1.1" 200 100 "-" "ua" 0.250\n'
    '1.2.3.4 - - [10/Apr/2026:15:00:00] "GET /b HTTP/1.1" 200 100 "-" "ua" 1.500\n'
)


def _post_preview(client: TestClient, content: bytes, name: str = "access.log"):  # type: ignore[no-untyped-def]
    return client.post(
        "/api/v1/ingest/preview",
        files={"file": (name, content, "text/plain")},
    )


def test_preview_apache_microseconds(client: TestClient) -> None:
    res = _post_preview(client, _APACHE_US.encode())
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["format"] == "apache_combined"
    assert body["lines_read"] == 3
    assert body["parsed"] == 2
    assert body["parse_errors"] == 1
    assert 0 < body["error_rate"] < 1
    assert body["truncated"] is False
    # Échantillon parsé exploitable par l'UI.
    assert body["sample"][0]["url_path"] == "/a"
    assert body["sample"][0]["response_time_ms"] == 123  # 123456 µs
    # Fenêtre temporelle en UTC (offset +0200 converti).
    assert body["window_start"].startswith("2026-04-10T12:00:00")
    assert body["window_end"].startswith("2026-04-10T13:00:00")
    # Télémétrie timezone + TTFB.
    assert body["timezone_offsets_seen"] == ["+0200"]
    assert body["timezone_naive_lines"] == 0
    assert body["response_time_unit_detected"] == "us"
    assert body["response_time_values"] == 2


def test_preview_apache_naive_seconds(client: TestClient) -> None:
    res = _post_preview(client, _APACHE_NAIVE_S.encode())
    assert res.status_code == 200
    body = res.json()
    assert body["timezone_offsets_seen"] == []
    assert body["timezone_naive_lines"] == 2
    assert body["timezone_assumed"] == "UTC"
    assert body["response_time_unit_detected"] == "s"
    assert body["sample"][0]["response_time_ms"] == 250


def test_preview_json_lines(client: TestClient) -> None:
    content = (
        b'{"timestamp":"2026-04-10T14:00:00Z","method":"GET","uri":"/x",'
        b'"status":200,"client_ip":"1.2.3.4","user_agent":"ua"}\n'
    )
    res = _post_preview(client, content, name="logs.jsonl")
    assert res.status_code == 200
    body = res.json()
    assert body["format"] == "json_lines"
    assert body["parsed"] == 1
    assert body["response_time_unit_detected"] == "none"


def test_preview_gzip_supported(client: TestClient) -> None:
    res = _post_preview(client, gzip.compress(_APACHE_US.encode()), name="access.log.gz")
    assert res.status_code == 200
    assert res.json()["format"] == "apache_combined"


def test_preview_truncated_gzip_422_not_500(client: TestClient) -> None:
    """Un .gz coupé en plein flux (client qui n'envoie que le début) donne
    un 422 actionnable, pas un 500."""
    full = gzip.compress((_APACHE_US * 50).encode())
    res = _post_preview(client, full[: len(full) // 2], name="access.log.gz")
    assert res.status_code == 422
    assert "tronqué" in res.json()["message"]


def test_preview_unknown_format(client: TestClient) -> None:
    res = _post_preview(client, b"random noise\nmore noise\n")
    assert res.status_code == 200
    body = res.json()
    assert body["format"] == "unknown"
    assert body["parsed"] == 0
    assert body["error_rate"] == 1.0


def test_preview_empty_file_422(client: TestClient) -> None:
    assert _post_preview(client, b"").status_code == 422


def test_preview_truncates_large_files(client: TestClient) -> None:
    """> 500 lignes : la preview s'arrête et le signale (truncated)."""
    line = '1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "GET /x HTTP/1.1" 200 100 "-" "ua"\n'
    res = _post_preview(client, (line * 800).encode())
    assert res.status_code == 200
    body = res.json()
    assert body["lines_read"] == 500
    assert body["truncated"] is True


def test_preview_does_not_create_session(client: TestClient, tmp_data_dir: Path) -> None:
    """La preview n'ingère rien : aucune session créée, pas de .duckdb."""
    _post_preview(client, _APACHE_US.encode())
    res = client.get("/api/v1/sessions")
    assert res.json()["total"] == 0
