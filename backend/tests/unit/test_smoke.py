"""Smoke tests — vérifient que la suite de tests + l'app FastAPI démarrent.

Ces tests servent de garde-fou minimal : si l'un d'eux casse, c'est qu'on a
brisé un invariant fondamental (import du package, création de l'app,
endpoint /health, présence des fixtures).
"""

from __future__ import annotations

from pathlib import Path

import pytest


def test_import_package() -> None:
    """Le package logs_analyzer est importable et expose une version."""
    import logs_analyzer

    assert logs_analyzer.__version__
    assert isinstance(logs_analyzer.__version__, str)


def test_create_app(tmp_data_dir: Path) -> None:
    """L'app FastAPI s'instancie sans erreur sous un data_dir éphémère."""
    from logs_analyzer.main import create_app

    app = create_app()
    assert app.title == "Logs Analyzer"


def test_health_endpoint(client) -> None:  # type: ignore[no-untyped-def]
    """GET /health renvoie 200 + status ok."""
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "version" in body


def test_settings_isolation(tmp_data_dir: Path) -> None:
    """`tmp_data_dir` redirige bien `Settings.data_dir`."""
    from logs_analyzer.config import data_dir, get_settings

    settings = get_settings()
    assert settings.data_dir == str(tmp_data_dir)
    assert data_dir() == tmp_data_dir
    assert (tmp_data_dir / "sessions").exists()


def test_metadata_init(tmp_data_dir: Path) -> None:
    """`metadata.init_db()` crée le schéma SQLite dans le tmpdir."""
    from logs_analyzer import metadata
    from logs_analyzer.config import metadata_db_path

    metadata.init_db()
    db_path = metadata_db_path()
    assert db_path.exists()
    assert db_path.parent == tmp_data_dir


@pytest.mark.parametrize(
    "fixture_name",
    [
        "apache_combined_sample.log",
        "apache_with_tz.log",
        "json_lines_sample.log",
        "cloudflare_sample.log",
    ],
)
def test_log_fixtures_present(logs_fixtures_dir: Path, fixture_name: str) -> None:
    """Les fixtures de logs livrées avec la suite de tests existent et ne sont pas vides."""
    f = logs_fixtures_dir / fixture_name
    assert f.exists(), f"Fixture manquante : {f}"
    assert f.stat().st_size > 0, f"Fixture vide : {f}"
