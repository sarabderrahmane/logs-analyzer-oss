"""Fixtures partagées pour la suite de tests logs-analyzer.

Pattern :
- `tmp_data_dir` isole chaque test sous un répertoire éphémère et reroute
  `Settings.data_dir` (via env var DATA_DIR) + invalide le cache `get_settings`.
- `client` retourne un `TestClient` FastAPI prêt à l'emploi (CORS, routers,
  metadata SQLite initialisée dans le tmpdir).
- `fixtures_dir` pointe vers `tests/fixtures/` pour les fichiers de log
  d'exemple (Apache, JSON, gzip, timezone-aware).

Aucun test ne doit toucher `/app/data` ou un disque persistant.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Filet de sécurité session-wide (exécuté au chargement du conftest, donc
# AVANT tout import applicatif, dans chaque worker xdist).
#
# Pourquoi : certains modules (celery_app, config) lisent les settings à
# l'IMPORT. Avec xdist, le premier import dans un worker peut précéder le
# monkeypatch de ``tmp_data_dir`` — settings prenait alors data_dir=/app/data
# (PermissionError sur CI ubuntu ; C:\app\data créé en douce sous Windows)
# et celery se configurait non-eager (jobs restaient "queued" → 409
# session_not_processed en cascade). Les fixtures per-test surchargent
# ensuite normalement ces valeurs.
# ---------------------------------------------------------------------------
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="logs-analyzer-tests-"))
os.environ.setdefault("CELERY_TASK_ALWAYS_EAGER", "true")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
os.environ.setdefault("IP_RANGES_AUTOSTART", "false")
os.environ.setdefault("IP_RANGES_REFRESH_HOURS", "0")

# ---------------------------------------------------------------------------
# Répertoires & isolation
# ---------------------------------------------------------------------------


@pytest.fixture()
def tmp_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Crée un répertoire de données éphémère pour la durée du test.

    - Override `DATA_DIR` (env) que pydantic-settings consomme.
    - Vide le cache LRU de `get_settings` avant et après le test.
    - Initialise les sous-répertoires (`sessions/`) attendus par le code.
    - Désactive l'autostart du service IP ranges (sinon chaque test qui
      instancie un TestClient ferait des HTTP réels vers Google/OpenAI →
      ~80s par test). Les tests qui veulent tester le service IP ranges
      le réactivent localement.
    - Désactive aussi le rate-limit en tests par défaut (fixé par chaque
      test qui veut le tester).
    """
    from logs_analyzer import config as config_mod
    from logs_analyzer.services import ip_ranges_service

    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("IP_RANGES_AUTOSTART", "false")
    monkeypatch.setenv("IP_RANGES_REFRESH_HOURS", "0")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    # T-B-10 — Celery en mode eager pour tests : exécute la task ingest
    # synchrone dans le worker pytest sans Redis.
    monkeypatch.setenv("CELERY_TASK_ALWAYS_EAGER", "true")
    config_mod.get_settings.cache_clear()
    ip_ranges_service.reset_service()
    try:
        yield tmp_path
    finally:
        config_mod.get_settings.cache_clear()
        ip_ranges_service.reset_service()


@pytest.fixture()
def fixtures_dir() -> Path:
    """Répertoire `tests/fixtures/` (logs d'exemple)."""
    return Path(__file__).parent / "fixtures"


@pytest.fixture()
def logs_fixtures_dir(fixtures_dir: Path) -> Path:
    return fixtures_dir / "logs"


# ---------------------------------------------------------------------------
# FastAPI client
# ---------------------------------------------------------------------------


@pytest.fixture()
def client(tmp_data_dir: Path) -> Iterator[object]:
    """TestClient FastAPI isolé. Recrée l'app à chaque test."""
    from fastapi.testclient import TestClient

    from logs_analyzer.main import create_app

    app = create_app()
    with TestClient(app) as c:
        yield c


# ---------------------------------------------------------------------------
# Helpers métier
# ---------------------------------------------------------------------------


@pytest.fixture()
def session_factory(tmp_data_dir: Path):
    """Crée une session metadata SQLite et retourne son ID.

    Usage :
        sid = session_factory(label="test", site_url="https://example.com")
    """
    from logs_analyzer import metadata

    def _create(*, label: str = "test-session", site_url: str = "https://example.com") -> str:
        sess = metadata.create_session(label=label, site_url=site_url)
        return sess.id

    return _create
