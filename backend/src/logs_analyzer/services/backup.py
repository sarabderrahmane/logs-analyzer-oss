"""Phase 4.5 (audit P1) — sauvegarde / restauration cohérentes du data_dir.

Trois familles de données, trois stratégies :

- **SQLite metadata** (``metadata.sqlite``) : ``sqlite3.Connection.backup()``
  — l'API native produit un snapshot transactionnellement cohérent même
  pendant des écritures concurrentes (compatible WAL, cf. sqlite_util).
- **DuckDB sessions** (``sessions/*.duckdb``) : copie fichier + ``.wal``
  éventuel, puis **validation** — la copie est ouverte en read-only et
  interrogée ; une copie corrompue (checkpoint concurrent) est retentée
  puis signalée. DuckDB rejoue son WAL à l'ouverture, donc copier les
  deux fichiers ensemble suffit hors écriture lourde. Pour un RPO strict,
  lancer le backup hors fenêtre d'ingestion (cf. docs/backup-restore.md).
- **Parquet froid** (``cold/``) + caches réingérables : copie simple —
  les parquets sont immuables une fois écrits.

Un ``manifest.json`` (horodatage UTC, fichiers, tailles, sha256) est écrit
à la racine du backup ; ``restore_backup`` le vérifie avant de toucher au
``data_dir`` cible.

CLI :
    python -m logs_analyzer.services.backup create  <dest_dir>
    python -m logs_analyzer.services.backup restore <src_dir> [--force]
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import structlog

from logs_analyzer.config import data_dir, metadata_db_path
from logs_analyzer.sqlite_util import connect_metadata

log = structlog.get_logger()

MANIFEST_NAME = "manifest.json"
_DUCKDB_COPY_RETRIES = 3


class BackupError(RuntimeError):
    """Backup ou restore impossible à mener de façon cohérente."""


@dataclass
class BackupReport:
    dest: str
    created_at: str
    metadata_backed_up: bool = False
    sessions: list[str] = field(default_factory=list)
    cold_files: int = 0
    warnings: list[str] = field(default_factory=list)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _backup_sqlite(dest: Path) -> bool:
    """Snapshot cohérent de la metadata via l'API backup de SQLite."""
    src_path = metadata_db_path()
    if not src_path.exists():
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    src = connect_metadata()
    try:
        dst = sqlite3.connect(str(dest))
        try:
            src.backup(dst)
            dst.commit()
        finally:
            dst.close()
    finally:
        src.close()
    return True


def _validate_duckdb_copy(path: Path) -> bool:
    """Ouvre la copie en read-only et exécute une requête témoin."""
    try:
        conn = duckdb.connect(str(path), read_only=True)
        try:
            conn.execute("SELECT COUNT(*) FROM duckdb_tables();")
        finally:
            conn.close()
        return True
    except duckdb.Error:
        return False


def _backup_duckdb_session(src: Path, dest: Path, warnings: list[str]) -> bool:
    """Copie un .duckdb (+ .wal) et valide l'ouverture de la copie."""
    wal = src.with_suffix(src.suffix + ".wal")
    for attempt in range(1, _DUCKDB_COPY_RETRIES + 1):
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        dest_wal = dest.with_suffix(dest.suffix + ".wal")
        if wal.exists():
            shutil.copy2(wal, dest_wal)
        elif dest_wal.exists():
            dest_wal.unlink()
        if _validate_duckdb_copy(dest):
            return True
        log.warning(
            "backup.duckdb_copy_invalid_retrying",
            session_file=src.name,
            attempt=attempt,
        )
    warnings.append(
        f"{src.name}: copie invalide après {_DUCKDB_COPY_RETRIES} tentatives "
        "(écriture concurrente probable) — relancer hors ingestion."
    )
    return False


def create_backup(dest_dir: str | Path) -> BackupReport:
    """Sauvegarde ``data_dir`` vers ``dest_dir`` (créé, doit être vide)."""
    dest = Path(dest_dir)
    if dest.exists() and any(dest.iterdir()):
        raise BackupError(f"destination non vide : {dest}")
    dest.mkdir(parents=True, exist_ok=True)

    src_root = data_dir()
    report = BackupReport(dest=str(dest), created_at=datetime.now(UTC).isoformat())

    # 1) SQLite metadata (snapshot transactionnel)
    report.metadata_backed_up = _backup_sqlite(dest / "metadata.sqlite")

    # 2) Sessions DuckDB
    sessions_src = src_root / "sessions"
    if sessions_src.exists():
        for db in sorted(sessions_src.glob("*.duckdb")):
            ok = _backup_duckdb_session(db, dest / "sessions" / db.name, report.warnings)
            if ok:
                report.sessions.append(db.name)

    # 3) Parquet froid (immuable) — arborescence cold/{session_id}/{yyyy-mm}.parquet
    cold_src = src_root / "cold"
    if cold_src.exists():
        for pq in sorted(cold_src.rglob("*.parquet")):
            rel = pq.relative_to(src_root)
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(pq, target)
            report.cold_files += 1

    # 4) Manifest avec checksums (vérifié au restore)
    files = {}
    for f in sorted(dest.rglob("*")):
        if f.is_file() and f.name != MANIFEST_NAME:
            rel_key = str(f.relative_to(dest)).replace("\\", "/")
            files[rel_key] = {"size": f.stat().st_size, "sha256": _sha256(f)}
    manifest = {
        "created_at": report.created_at,
        "source_data_dir": str(src_root),
        "files": files,
        "warnings": report.warnings,
    }
    (dest / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    log.info(
        "backup.done",
        dest=str(dest),
        sessions=len(report.sessions),
        cold_files=report.cold_files,
        warnings=len(report.warnings),
    )
    return report


def restore_backup(src_dir: str | Path, *, force: bool = False) -> dict[str, int]:
    """Restaure un backup vers ``data_dir``.

    Refuse d'écraser un ``data_dir`` contenant déjà des données, sauf
    ``force=True`` (les fichiers homonymes sont alors remplacés — arrêter
    l'API et les workers avant).
    """
    src = Path(src_dir)
    manifest_path = src / MANIFEST_NAME
    if not manifest_path.exists():
        raise BackupError(f"manifest absent : {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    # Intégrité avant toute écriture.
    for rel, meta in manifest.get("files", {}).items():
        f = src / rel
        if not f.exists():
            raise BackupError(f"fichier manquant dans le backup : {rel}")
        if _sha256(f) != meta["sha256"]:
            raise BackupError(f"checksum invalide (backup corrompu) : {rel}")

    dst_root = data_dir()
    has_data = metadata_db_path().exists() or any((dst_root / "sessions").glob("*.duckdb"))
    if has_data and not force:
        raise BackupError(
            f"data_dir non vide : {dst_root} — utiliser force=True (ou --force) "
            "après avoir arrêté l'API et les workers."
        )

    restored = 0
    for rel in manifest.get("files", {}):
        target = dst_root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src / rel, target)
        restored += 1
    # Un vieux WAL SQLite local ne doit pas polluer la base restaurée.
    for stale in (
        metadata_db_path().with_name("metadata.sqlite-wal"),
        metadata_db_path().with_name("metadata.sqlite-shm"),
    ):
        if "metadata.sqlite" in manifest.get("files", {}) and stale.exists():
            stale.unlink()

    log.info("backup.restore_done", src=str(src), files=restored, data_dir=str(dst_root))
    return {"files": restored}


def _main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == "create":
        report = create_backup(argv[1])
        print(  # noqa: T201 — sortie CLI
            f"backup OK -> {report.dest} "
            f"(metadata={report.metadata_backed_up}, sessions={len(report.sessions)}, "
            f"cold={report.cold_files}, warnings={len(report.warnings)})"
        )
        for w in report.warnings:
            print(f"  ! {w}")  # noqa: T201
        return 1 if report.warnings else 0
    if len(argv) >= 2 and argv[0] == "restore":
        out = restore_backup(argv[1], force="--force" in argv[2:])
        print(f"restore OK <- {argv[1]} ({out['files']} fichiers)")  # noqa: T201
        return 0
    print(  # noqa: T201
        "usage: python -m logs_analyzer.services.backup create <dest_dir>\n"
        "       python -m logs_analyzer.services.backup restore <src_dir> [--force]"
    )
    return 2


if __name__ == "__main__":  # pragma: no cover
    sys.exit(_main(sys.argv[1:]))
