"""T-B-34 — ingestion delta (mode=replace|append|dedup)."""

from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient


def _create_session(client: TestClient) -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "L", "site_url": "https://example.com"},
    )
    return res.json()["id"]


def _upload(
    client: TestClient,
    sid: str,
    log_path: Path,
    *,
    mode: str = "append",
) -> int:
    """Upload + retourne total_hits courant via /stats."""
    log_content = log_path.read_bytes()
    res = client.post(
        f"/api/v1/sessions/{sid}/upload?mode={mode}",
        files={"file": ("x.log", io.BytesIO(log_content), "text/plain")},
    )
    assert res.status_code == 202, res.text
    stats = client.get(f"/api/v1/sessions/{sid}/stats").json()
    return int(stats.get("total_hits", 0))


def test_dedup_same_file_twice_unchanged_total(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_session(client)
    log_path = logs_fixtures_dir / "apache_combined_sample.log"
    n1 = _upload(client, sid, log_path, mode="append")
    assert n1 > 0
    n2 = _upload(client, sid, log_path, mode="dedup")
    assert n2 == n1


def test_append_double_doubles(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_session(client)
    log_path = logs_fixtures_dir / "apache_combined_sample.log"
    n1 = _upload(client, sid, log_path, mode="append")
    n2 = _upload(client, sid, log_path, mode="append")
    assert n2 == 2 * n1


def test_replace_resets_then_inserts(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_session(client)
    log_path = logs_fixtures_dir / "apache_combined_sample.log"
    n1 = _upload(client, sid, log_path, mode="append")
    n2 = _upload(client, sid, log_path, mode="replace")
    assert n2 == n1


def test_session_metadata_counters_cumulative_after_multi_file(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    """Audit P0.3 — les métadonnées de session (GET /sessions/{id}) doivent
    refléter le CUMUL après plusieurs fichiers, pas le dernier fichier.

    L'ancien code écrasait ``total_hits`` avec les compteurs du fichier
    courant : /stats (DuckDB) était juste mais la liste des sessions et
    ses KPI ne montraient que le dernier upload. Ce test vérifie la
    métadonnée, pas /stats — c'était l'angle mort du test append existant.
    """
    sid = _create_session(client)
    log_path = logs_fixtures_dir / "apache_combined_sample.log"
    db_total_1 = _upload(client, sid, log_path, mode="replace")
    meta_1 = client.get(f"/api/v1/sessions/{sid}").json()
    db_total_2 = _upload(client, sid, log_path, mode="append")
    meta_2 = client.get(f"/api/v1/sessions/{sid}").json()

    assert db_total_2 == 2 * db_total_1
    assert meta_1["total_hits"] == db_total_1
    assert meta_2["total_hits"] == db_total_2, (
        "les métadonnées de session doivent porter le cumul multi-fichiers"
    )
    # Même fichier uploadé deux fois → chaque compteur doit doubler.
    assert meta_1["googlebot_hits"] > 0
    assert meta_2["googlebot_hits"] == 2 * meta_1["googlebot_hits"]
    assert meta_2["ai_bot_hits"] == 2 * meta_1["ai_bot_hits"]
    # La fenêtre temporelle cumulée couvre les deux fichiers (identiques ici).
    assert meta_2["window_start"] == meta_1["window_start"]
    assert meta_2["window_end"] == meta_1["window_end"]


def test_invalid_mode_returns_422(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_session(client)
    log_content = (logs_fixtures_dir / "apache_combined_sample.log").read_bytes()
    res = client.post(
        f"/api/v1/sessions/{sid}/upload?mode=overwrite",
        files={"file": ("x.log", io.BytesIO(log_content), "text/plain")},
    )
    assert res.status_code == 422
