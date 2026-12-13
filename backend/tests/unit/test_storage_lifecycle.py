"""T-B-56 — Tests lifecycle DuckDB + Parquet froid.

Acceptance criterion : "100 hits anciens → migrés en parquet, query
toujours visible. Disk usage hot DB diminue."
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from logs_analyzer import metadata
from logs_analyzer.config import cold_storage_dir, session_db_path
from logs_analyzer.schema import LogHit
from logs_analyzer.services.storage_lifecycle import (
    archive_session_hits,
    cold_parquets_info,
    compact_session,
    purge_old_cold_parquets,
    query_session_all_hits,
    run_full_lifecycle,
)
from logs_analyzer.storage import init_db, insert_hits


def _hit(ts: datetime, *, status: int = 200, family: str = "googlebot") -> LogHit:
    return LogHit(
        ts=ts,
        method="GET",
        url_path="/p",
        url_query="",
        status=status,
        bytes_sent=100,
        response_time_ms=10,
        client_ip="1.2.3.4",
        user_agent="UA",
        referer="",
        bot_family=family,
        bot_subtype="",
        bot_verified=True,
        bot_spoofed=False,
    )


def _make_session_with_old_and_new(tmp_data_dir: Path) -> str:
    """100 hits il y a 6 mois + 50 hits aujourd'hui."""
    s = metadata.create_session(label="lifecycle", site_url="https://x.example")
    init_db(s.id)
    now = datetime.now(UTC)
    six_months_ago = now - timedelta(days=180)
    old = [_hit(six_months_ago + timedelta(minutes=i)) for i in range(100)]
    recent = [_hit(now - timedelta(minutes=i)) for i in range(50)]
    insert_hits(s.id, old + recent)
    return s.id


def test_archive_old_hits_moves_them_to_parquet(tmp_data_dir: Path) -> None:
    """Acceptance T-B-56 : 100 anciens hits sont déplacés en parquet,
    hot DB ne garde que les 50 récents."""
    sid = _make_session_with_old_and_new(tmp_data_dir)

    result = archive_session_hits(sid, hot_days=30)

    assert result["archived_rows"] == 100
    assert result["hot_remaining"] == 50
    assert len(result["months"]) >= 1
    # Parquets créés sous cold/{session_id}/
    cold = cold_storage_dir(sid)
    parquets = list(cold.glob("*.parquet"))
    assert parquets, "aucun parquet créé"


def test_query_all_hits_sees_hot_plus_cold(tmp_data_dir: Path) -> None:
    """Après archive, ``query_session_all_hits`` rend les 150 hits :
    50 du hot + 100 du parquet."""
    sid = _make_session_with_old_and_new(tmp_data_dir)
    archive_session_hits(sid, hot_days=30)

    rows = query_session_all_hits(sid, "SELECT COUNT(*) FROM log_hits_all")
    assert rows[0][0] == 150

    # ``log_hits`` (hot only) ne voit que 50.
    from logs_analyzer.storage import session_db_connection

    with session_db_connection(sid, read_only=True) as conn:
        hot_count = conn.execute("SELECT COUNT(*) FROM log_hits").fetchone()[0]
    assert hot_count == 50


def test_archive_idempotent_when_no_old_hits(tmp_data_dir: Path) -> None:
    """Session sans hits anciens → archive no-op."""
    s = metadata.create_session(label="recent", site_url="https://x.example")
    init_db(s.id)
    insert_hits(s.id, [_hit(datetime.now(UTC) - timedelta(minutes=5))])

    result = archive_session_hits(s.id, hot_days=30)
    assert result["archived_rows"] == 0
    assert result["months"] == []
    assert result["hot_remaining"] == 1
    assert list(cold_storage_dir(s.id).glob("*.parquet")) == []


def test_archive_merges_into_existing_parquet(tmp_data_dir: Path) -> None:
    """Deux runs successifs pour le même mois → le parquet est mergé,
    pas écrasé. Préserve les hits archivés au tick précédent même si
    l'ingest a posé de nouveaux hits anciens entre les ticks."""
    s = metadata.create_session(label="merge", site_url="https://x.example")
    init_db(s.id)
    six_months_ago = datetime.now(UTC) - timedelta(days=180)

    # Tick 1
    insert_hits(s.id, [_hit(six_months_ago + timedelta(minutes=i)) for i in range(20)])
    r1 = archive_session_hits(s.id, hot_days=30)
    assert r1["archived_rows"] == 20

    # Tick 2 — nouveaux hits anciens du même mois
    insert_hits(s.id, [_hit(six_months_ago + timedelta(minutes=100 + i)) for i in range(15)])
    r2 = archive_session_hits(s.id, hot_days=30)
    assert r2["archived_rows"] == 15

    # Le parquet doit contenir les 35 hits.
    rows = query_session_all_hits(s.id, "SELECT COUNT(*) FROM log_hits_all")
    assert rows[0][0] == 35


def test_compact_session_runs_without_error(tmp_data_dir: Path) -> None:
    """``VACUUM`` + ``ANALYZE`` doit s'exécuter sans erreur même sur une
    DB minimale. Le gain en bytes est best-effort (DuckDB ne libère pas
    toujours physiquement immédiatement)."""
    sid = _make_session_with_old_and_new(tmp_data_dir)
    # On force d'abord un archive pour qu'il y ait quelque chose à compacter.
    archive_session_hits(sid, hot_days=30)

    result = compact_session(sid)
    assert "db_bytes_before" in result
    assert "db_bytes_after" in result
    assert result["duration_ms"] >= 0
    # Le fichier .duckdb existe toujours.
    assert session_db_path(sid).exists()


def test_purge_old_cold_disabled_by_default(tmp_data_dir: Path) -> None:
    """``retention_cold_days=0`` (default) → no-op même si des parquets
    existent."""
    sid = _make_session_with_old_and_new(tmp_data_dir)
    archive_session_hits(sid, hot_days=30)

    before = len(list(cold_storage_dir(sid).glob("*.parquet")))
    assert before >= 1

    purge = purge_old_cold_parquets(sid, cold_days=0)
    assert purge["deleted"] == 0
    assert purge["kept"] == before


def test_purge_old_cold_deletes_expired_months(tmp_data_dir: Path) -> None:
    """Avec ``cold_days`` actif, les parquets dont le mois est antérieur
    au cutoff sont supprimés ; les autres restent."""
    s = metadata.create_session(label="purge", site_url="https://x.example")
    init_db(s.id)
    # Fabrique 2 parquets : un ancien (2 ans), un récent (1 mois).
    very_old = datetime.now(UTC) - timedelta(days=730)
    recent_old = datetime.now(UTC) - timedelta(days=45)
    insert_hits(
        s.id,
        [_hit(very_old), _hit(recent_old)],
    )
    archive_session_hits(s.id, hot_days=30)

    files_before = sorted(p.name for p in cold_storage_dir(s.id).glob("*.parquet"))
    assert len(files_before) == 2

    # Purge agressive : 60 jours → le parquet de 2 ans saute, l'autre reste.
    purge = purge_old_cold_parquets(s.id, cold_days=60)
    assert purge["deleted"] == 1
    assert purge["kept"] == 1


def test_cold_parquets_info_reports_count_and_size(tmp_data_dir: Path) -> None:
    sid = _make_session_with_old_and_new(tmp_data_dir)
    archive_session_hits(sid, hot_days=30)

    info = cold_parquets_info(sid)
    assert info["count"] >= 1
    assert info["total_bytes"] > 0
    assert all(f["bytes"] > 0 for f in info["files"])


def test_run_full_lifecycle_chains_archive_purge_compact(tmp_data_dir: Path) -> None:
    """``run_full_lifecycle`` enchaîne les 3 étapes et retourne le résumé.
    Compact est skip si rien n'a été archivé (aucun bénéfice attendu)."""
    sid = _make_session_with_old_and_new(tmp_data_dir)

    res = run_full_lifecycle(sid, hot_days=30, cold_days=0)
    assert res["archive"]["archived_rows"] == 100
    assert res["purge"]["deleted"] == 0  # cold_days=0
    assert res["compact"] is not None
    assert "db_bytes_before" in res["compact"]


def test_run_full_lifecycle_skips_compact_when_no_archive(
    tmp_data_dir: Path,
) -> None:
    s = metadata.create_session(label="recent", site_url="https://x.example")
    init_db(s.id)
    insert_hits(s.id, [_hit(datetime.now(UTC) - timedelta(minutes=5))])

    res = run_full_lifecycle(s.id, hot_days=30, cold_days=0)
    assert res["archive"]["archived_rows"] == 0
    assert res["compact"] is None  # rien à compacter


def test_lifecycle_tick_disabled_by_default(tmp_data_dir: Path) -> None:
    """``lifecycle_enabled=False`` (default) → tick no-op."""
    from logs_analyzer.tasks.lifecycle_task import lifecycle_tick

    result = lifecycle_tick()
    assert result == {"skipped": "disabled"}


def test_lifecycle_tick_runs_when_enabled(
    tmp_data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Tick activé : itère les sessions ``processed`` et applique le
    pipeline. Une session ``created`` (non processed) doit être ignorée."""
    from logs_analyzer.config import get_settings
    from logs_analyzer.tasks.lifecycle_task import lifecycle_tick

    sid = _make_session_with_old_and_new(tmp_data_dir)
    metadata.update_session(sid, status="processed")
    # Une seconde session laissée en ``created`` doit être ignorée.
    metadata.create_session(label="skip", site_url="https://x.example")

    monkeypatch.setenv("LIFECYCLE_ENABLED", "true")
    get_settings.cache_clear()
    try:
        result = lifecycle_tick()
    finally:
        get_settings.cache_clear()

    assert result["scanned"] == 1
    assert result["archived_rows_total"] == 100
    assert result["errors"] == 0
