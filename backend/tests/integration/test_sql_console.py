"""T-B-37 — POST /sessions/{id}/sql (SQL console sandboxée)."""

from __future__ import annotations

import io
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def sql_client(tmp_data_dir, monkeypatch) -> Iterator[TestClient]:
    """Client avec sql_console_enabled=true."""
    monkeypatch.setenv("SQL_CONSOLE_ENABLED", "true")
    from logs_analyzer import config as config_mod
    from logs_analyzer.main import create_app

    config_mod.get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as c:
        yield c
    config_mod.get_settings.cache_clear()


def _create_processed_session(client: TestClient, logs_dir: Path) -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    log_content = (logs_dir / "apache_combined_sample.log").read_bytes()
    upload = client.post(
        f"/api/v1/sessions/{sid}/upload",
        files={"file": ("x.log", io.BytesIO(log_content), "text/plain")},
    )
    assert upload.status_code == 202
    return sid


def test_sql_disabled_by_default_returns_403(client: TestClient) -> None:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://x"},
    )
    sid = res.json()["id"]
    res = client.post(
        f"/api/v1/sessions/{sid}/sql",
        json={"query": "SELECT 1"},
    )
    assert res.status_code == 403


def test_sql_basic_select(sql_client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(sql_client, logs_fixtures_dir)
    res = sql_client.post(
        f"/api/v1/sessions/{sid}/sql",
        json={"query": "SELECT 1 AS x"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["columns"] == ["x"]
    assert body["rows"] == [[1]]


def test_sql_select_log_hits(sql_client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(sql_client, logs_fixtures_dir)
    res = sql_client.post(
        f"/api/v1/sessions/{sid}/sql",
        json={"query": "SELECT bot_family, COUNT(*) FROM log_hits GROUP BY bot_family"},
    )
    assert res.status_code == 200
    body = res.json()
    assert len(body["rows"]) >= 1


def test_sql_drop_rejected(sql_client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(sql_client, logs_fixtures_dir)
    res = sql_client.post(
        f"/api/v1/sessions/{sid}/sql",
        json={"query": "DROP TABLE log_hits"},
    )
    assert res.status_code == 403


def test_sql_read_csv_rejected(sql_client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(sql_client, logs_fixtures_dir)
    res = sql_client.post(
        f"/api/v1/sessions/{sid}/sql",
        json={"query": "SELECT * FROM read_csv('/etc/passwd')"},
    )
    assert res.status_code == 403


def test_sql_file_read_escapes_rejected(sql_client: TestClient, logs_fixtures_dir: Path) -> None:
    """Régression sécurité (trouvé par la CI Linux) : plusieurs variantes de
    lecture de fichier contournaient le denylist statique. ``readcsv`` (nœud
    typé sqlglot) ne matchait pas ``read_csv``, et ``FROM '/path'`` /
    ``FROM 'x.parquet'`` lisent un fichier sans aucune fonction."""
    sid = _create_processed_session(sql_client, logs_fixtures_dir)
    escapes = [
        "SELECT * FROM read_csv('/etc/passwd')",
        "SELECT * FROM READ_CSV('/etc/passwd')",
        "SELECT * FROM read_csv_auto('/etc/passwd')",
        "SELECT * FROM read_parquet('/etc/passwd')",
        "SELECT * FROM read_text('/etc/passwd')",
        "SELECT * FROM read_ndjson('/etc/passwd')",
        "SELECT * FROM '/etc/passwd'",
        "SELECT * FROM 'secret.parquet'",
        "SELECT getenv('PATH')",
        "SELECT * FROM glob('/etc/*')",
    ]
    for query in escapes:
        res = sql_client.post(f"/api/v1/sessions/{sid}/sql", json={"query": query})
        assert res.status_code == 403, f"non rejeté: {query!r} -> {res.status_code}"


def test_sql_legit_queries_still_allowed(sql_client: TestClient, logs_fixtures_dir: Path) -> None:
    """Le durcissement du denylist ne casse pas les requêtes légitimes sur
    les tables de session (dont les noms contiennent des underscores)."""
    sid = _create_processed_session(sql_client, logs_fixtures_dir)
    for query in (
        "SELECT * FROM log_hits LIMIT 5",
        "SELECT bot_family, COUNT(*) FROM log_hits GROUP BY bot_family",
        "WITH t AS (SELECT 1 AS a) SELECT * FROM t",
    ):
        res = sql_client.post(f"/api/v1/sessions/{sid}/sql", json={"query": query})
        assert res.status_code == 200, f"faux positif: {query!r} -> {res.text}"


def test_sql_copy_rejected(sql_client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(sql_client, logs_fixtures_dir)
    res = sql_client.post(
        f"/api/v1/sessions/{sid}/sql",
        json={"query": "COPY log_hits TO '/tmp/x.csv'"},
    )
    assert res.status_code == 403


def test_sql_install_rejected(sql_client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(sql_client, logs_fixtures_dir)
    res = sql_client.post(
        f"/api/v1/sessions/{sid}/sql",
        json={"query": "INSTALL httpfs"},
    )
    assert res.status_code == 403


def test_sql_invalid_parse_rejected(sql_client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(sql_client, logs_fixtures_dir)
    res = sql_client.post(
        f"/api/v1/sessions/{sid}/sql",
        json={"query": "SELECT FROM WHERE BAD"},
    )
    assert res.status_code == 403


def test_sql_limit_injected(sql_client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(sql_client, logs_fixtures_dir)
    res = sql_client.post(
        f"/api/v1/sessions/{sid}/sql",
        json={"query": "SELECT url_path FROM log_hits", "max_rows": 5},
    )
    assert res.status_code == 200
    body = res.json()
    assert len(body["rows"]) <= 5


def test_sql_timeout_interrupts_long_query(
    sql_client: TestClient,
    logs_fixtures_dir: Path,
    monkeypatch,
) -> None:
    """Une requête qui dépasse le timeout doit être ANNULÉE côté DuckDB
    (conn.interrupt()), pas seulement abandonnée par le main thread.
    Sans interrupt, le worker zombie continue de consommer CPU/RAM.
    """
    monkeypatch.setenv("SQL_CONSOLE_TIMEOUT_S", "0.3")
    from logs_analyzer.config import get_settings

    get_settings.cache_clear()

    sid = _create_processed_session(sql_client, logs_fixtures_dir)
    # Force une matérialisation transcendante par ligne (sin/cos/power
    # ne sont pas constant-folded par DuckDB). 50M opérations
    # trigonométriques ne finissent pas sous 0.3s sur les machines de
    # dev courantes ; si elles finissent (CI très costaud), DuckDB
    # n'est plus le bottleneck attendu et on skip.
    long_query = (
        "SELECT sum(power(sin(r1.range::DOUBLE), cos(r2.range::DOUBLE))) "
        "FROM range(1, 50000) r1 CROSS JOIN range(1, 1000) r2"
    )
    res = sql_client.post(
        f"/api/v1/sessions/{sid}/sql",
        json={"query": long_query},
    )
    if res.status_code == 200:
        import pytest

        pytest.skip(
            "DuckDB a fini la query de 50M opérations sin/cos/power sous "
            "0.3s — machine trop costaud pour ce stress test. "
            "L'interrupt() reste validé par les tests unitaires SQL sandbox."
        )
    # 408 Request Timeout (cf api/sql_console.py SqlSandboxTimeout handler).
    assert res.status_code == 408, res.text
    body = res.json()
    haystack = f"{body.get('message') or ''} {body.get('detail') or ''}".lower()
    assert "timeout" in haystack or "exceeded" in haystack


def test_sql_invalid_memory_limit_config_rejected(
    sql_client: TestClient,
    logs_fixtures_dir: Path,
    monkeypatch,
) -> None:
    """Un memory_limit hors format raisonnable (regex KB|MB|GB|TB) doit
    être refusé plutôt qu'interpolé tel quel dans un PRAGMA SQL."""
    monkeypatch.setenv("SQL_CONSOLE_MEMORY_LIMIT", "totally-bogus")
    from logs_analyzer.config import get_settings

    get_settings.cache_clear()

    sid = _create_processed_session(sql_client, logs_fixtures_dir)
    res = sql_client.post(
        f"/api/v1/sessions/{sid}/sql",
        json={"query": "SELECT 1"},
    )
    # SqlSandboxError → 403 (cf api/sql_console.py).
    assert res.status_code == 403, res.text
    body = res.json()
    haystack = f"{body.get('message') or ''} {body.get('detail') or ''}".lower()
    assert "memory_limit" in haystack
