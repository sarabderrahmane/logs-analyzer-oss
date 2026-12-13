"""T-B-07 — Tests du service IP ranges (cache disque + refresh + métriques)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from logs_analyzer.bot_verifier import IpRangeStore
from logs_analyzer.services import ip_ranges_service
from logs_analyzer.services.ip_ranges_service import (
    IpRangesService,
    get_service,
    reset_service,
)


@pytest.fixture(autouse=True)
def _reset(tmp_data_dir):  # type: ignore[no-untyped-def]
    reset_service()
    yield
    reset_service()


def test_get_service_singleton(tmp_data_dir: Path) -> None:
    s1 = get_service()
    s2 = get_service()
    assert s1 is s2


def test_load_from_cache_empty_dir(tmp_data_dir: Path) -> None:
    """Aucun fichier cache → 0 opérateurs chargés, pas d'erreur."""
    s = IpRangesService()
    n = s.load_from_cache()
    assert n == 0
    assert s.store.ranges_by_operator == {}


def test_load_from_cache_with_files(tmp_data_dir: Path) -> None:
    """Format simplifié `{operator, saved_at, cidrs}` → store rempli."""
    from logs_analyzer.config import ip_ranges_cache_dir

    cache_dir = ip_ranges_cache_dir()
    payload = {
        "operator": "google",
        "saved_at": datetime.now(UTC).isoformat(),
        "cidrs": ["66.249.66.0/24", "66.249.64.0/19"],
    }
    (cache_dir / "google.json").write_text(json.dumps(payload), encoding="utf-8")

    s = IpRangesService()
    n = s.load_from_cache()
    assert n == 1
    assert "google" in s.store.ranges_by_operator
    assert len(s.store.ranges_by_operator["google"]) == 2


def test_load_from_cache_legacy_payload_format(tmp_data_dir: Path) -> None:
    """Format brut Google `{prefixes: [{ipv4Prefix: ...}]}` → toujours supporté."""
    from logs_analyzer.config import ip_ranges_cache_dir

    cache_dir = ip_ranges_cache_dir()
    payload = {
        "creationTime": "2026-04-01",
        "prefixes": [
            {"ipv4Prefix": "66.249.66.0/24"},
            {"ipv6Prefix": "2001:4860::/32"},
        ],
    }
    (cache_dir / "google.json").write_text(json.dumps(payload), encoding="utf-8")

    s = IpRangesService()
    s.load_from_cache()
    assert "google" in s.store.ranges_by_operator
    assert len(s.store.ranges_by_operator["google"]) == 2


def test_save_to_cache_atomic(tmp_data_dir: Path) -> None:
    from logs_analyzer.config import ip_ranges_cache_dir

    s = IpRangesService()
    cidrs = ["1.2.3.0/24", "2.3.4.0/24"]
    s._save_to_cache("google", cidrs)

    target = ip_ranges_cache_dir() / "google.json"
    assert target.exists()
    body = json.loads(target.read_text(encoding="utf-8"))
    assert body["operator"] == "google"
    assert body["cidrs"] == cidrs


def test_metrics_initial_state(tmp_data_dir: Path) -> None:
    s = IpRangesService()
    m = s.metrics()
    assert m.last_refresh_at is None
    assert m.last_refresh_age_seconds is None
    assert m.cidr_count_by_operator == {}
    assert m.refresh_count == 0


def test_metrics_after_synthetic_refresh(tmp_data_dir: Path) -> None:
    """Sans réseau : on injecte un store directement et on vérifie les métriques."""
    s = IpRangesService()
    s.store = IpRangeStore()
    s.store.add_ranges("google", ["66.249.66.0/24"])
    s.store.add_ranges("openai", ["13.66.0.0/16", "13.67.0.0/16"])
    s.last_refresh_at = datetime.now(UTC)
    s.refresh_count = 1
    s.sources_ok = 2

    m = s.metrics()
    assert m.cidr_count_by_operator == {"google": 1, "openai": 2}
    assert m.refresh_count == 1
    assert m.sources_ok == 2
    assert m.last_refresh_age_seconds is not None
    assert m.last_refresh_age_seconds < 5  # juste posé


@pytest.mark.asyncio
async def test_start_skips_network_when_autostart_off(tmp_data_dir: Path) -> None:
    """Avec ip_ranges_autostart=false, start() ne fait que charger le cache."""
    s = IpRangesService()
    await s.start()
    # Pas de task créée
    assert s._refresh_task is None
    # Pas de refresh tenté → last_refresh_at None
    assert s.last_refresh_at is None
    await s.stop()


@pytest.mark.asyncio
async def test_refresh_once_resilient_to_network_failure(
    tmp_data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Si tous les opérateurs échouent, on garde le store précédent + warning."""
    s = IpRangesService()
    # State initial : store avec une entry
    s.store.add_ranges("google", ["66.249.66.0/24"])
    initial_cidrs = list(s.store.ranges_by_operator["google"])

    # Mock fetch_ip_ranges → store vide (toutes sources KO)
    async def fake_fetch(timeout: float = 10.0) -> IpRangeStore:  # noqa: ASYNC109
        store = IpRangeStore()
        # Aucune source ajoutée
        return store

    monkeypatch.setattr(ip_ranges_service, "fetch_ip_ranges", fake_fetch)

    await s.refresh_once()
    # Store inchangé
    assert s.store.ranges_by_operator["google"] == initial_cidrs


@pytest.mark.asyncio
async def test_refresh_once_swaps_store_on_success(
    tmp_data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Si au moins 1 opérateur OK, on bascule le store."""
    s = IpRangesService()

    async def fake_fetch(timeout: float = 10.0) -> IpRangeStore:  # noqa: ASYNC109
        store = IpRangeStore()
        store.add_ranges("google", ["1.2.3.0/24", "4.5.6.0/24"])
        return store

    monkeypatch.setattr(ip_ranges_service, "fetch_ip_ranges", fake_fetch)

    await s.refresh_once()
    assert s.last_refresh_at is not None
    assert s.refresh_count == 1
    assert len(s.store.ranges_by_operator["google"]) == 2

    # Cache disque écrit
    from logs_analyzer.config import ip_ranges_cache_dir

    cache_file = ip_ranges_cache_dir() / "google.json"
    assert cache_file.exists()
    body = json.loads(cache_file.read_text(encoding="utf-8"))
    assert "1.2.3.0/24" in body["cidrs"]


@pytest.mark.asyncio
async def test_stop_cancels_task(tmp_data_dir: Path) -> None:
    """stop() est sûr même si start() n'a pas créé de task."""
    s = IpRangesService()
    await s.stop()  # no-op
    assert s._refresh_task is None
