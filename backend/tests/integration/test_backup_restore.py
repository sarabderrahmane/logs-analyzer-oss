"""Phase 4.5 (audit P1) — round-trip backup → wipe → restore."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from logs_analyzer import metadata
from logs_analyzer.config import data_dir, metadata_db_path
from logs_analyzer.schema import LogHit
from logs_analyzer.services import backup as backup_mod
from logs_analyzer.storage import init_db, insert_hits, query


def _seed(session_factory) -> str:  # type: ignore[no-untyped-def]
    sid = session_factory()
    init_db(sid)
    base = datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC)
    hits = [
        LogHit(
            ts=base,
            url_path=f"/page-{i}",
            status=200,
            client_ip="66.249.66.1",
            user_agent="Mozilla/5.0 (compatible; Googlebot/2.1)",
        )
        for i in range(25)
    ]
    insert_hits(sid, hits)
    return sid


def test_backup_restore_round_trip(tmp_data_dir: Path, tmp_path: Path, session_factory) -> None:  # type: ignore[no-untyped-def]
    sid = _seed(session_factory)
    # Un parquet froid factice (immuable, copié tel quel).
    cold = data_dir() / "cold" / sid
    cold.mkdir(parents=True, exist_ok=True)
    (cold / "2026-01.parquet").write_bytes(b"PAR1fakePAR1")

    dest = tmp_path / "bk"
    report = backup_mod.create_backup(dest)
    assert report.metadata_backed_up is True
    assert f"{sid}.duckdb" in report.sessions
    assert report.cold_files == 1
    assert report.warnings == []
    manifest = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
    assert f"sessions/{sid}.duckdb" in manifest["files"]

    # Wipe : on détruit metadata + sessions + cold.
    metadata_db_path().unlink()
    for f in (data_dir() / "sessions").glob("*"):
        f.unlink()
    (cold / "2026-01.parquet").unlink()

    out = backup_mod.restore_backup(dest)
    assert out["files"] >= 3

    # Données de session revenues et lisibles.
    rows = query(sid, "SELECT COUNT(*) FROM log_hits")
    assert rows[0][0] == 25
    # Metadata revenue : la session existe avec ses compteurs.
    s = metadata.get_session(sid)
    assert s is not None
    # Parquet froid revenu à l'identique.
    assert (cold / "2026-01.parquet").read_bytes() == b"PAR1fakePAR1"


def test_backup_refuses_non_empty_destination(tmp_data_dir: Path, tmp_path: Path) -> None:
    dest = tmp_path / "bk"
    dest.mkdir()
    (dest / "junk.txt").write_text("x", encoding="utf-8")
    with pytest.raises(backup_mod.BackupError, match="non vide"):
        backup_mod.create_backup(dest)


def test_restore_refuses_non_empty_data_dir_without_force(
    tmp_data_dir: Path, tmp_path: Path, session_factory
) -> None:  # type: ignore[no-untyped-def]
    _seed(session_factory)
    dest = tmp_path / "bk"
    backup_mod.create_backup(dest)
    # data_dir contient toujours les données → refus sans force.
    with pytest.raises(backup_mod.BackupError, match="data_dir non vide"):
        backup_mod.restore_backup(dest)
    # Avec force : passe.
    out = backup_mod.restore_backup(dest, force=True)
    assert out["files"] >= 1


def test_restore_rejects_corrupted_backup(
    tmp_data_dir: Path, tmp_path: Path, session_factory
) -> None:  # type: ignore[no-untyped-def]
    sid = _seed(session_factory)
    dest = tmp_path / "bk"
    backup_mod.create_backup(dest)
    # Corrompt le fichier de session dans le backup.
    victim = dest / "sessions" / f"{sid}.duckdb"
    victim.write_bytes(b"corrupted")
    with pytest.raises(backup_mod.BackupError, match="checksum"):
        backup_mod.restore_backup(dest, force=True)
