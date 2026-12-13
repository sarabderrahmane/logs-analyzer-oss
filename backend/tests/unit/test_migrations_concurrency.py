"""Régression — migrations SQLite concurrentes (bug attrapé par le smoke prod).

4 workers gunicorn bootent en parallèle et appliquent les migrations sur
la même DB metadata : sans sérialisation, deux workers voient la même
version absente et insèrent le même ``INSERT INTO _schema_version*`` →
``sqlite3.IntegrityError: UNIQUE constraint failed`` → worker exit code 3
→ conteneur unhealthy. Le correctif est le verrou fichier inter-processus
de ``migrations/_lock.py``.

Le test utilise des threads avec chacun SA connexion SQLite et un
``Barrier`` de départ : la course (lecture de version puis INSERT
concurrents) est identique à celle des workers gunicorn, et le verrou
fichier contend aussi entre fds d'un même process. (Une première version
en ``ProcessPoolExecutor`` reproduisait la topologie process réelle mais
crashait les workers pytest-xdist sous Windows — la validation
multi-process réelle est couverte par le smoke test prod.)
"""

from __future__ import annotations

import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

N_WORKERS = 4


def _run_concurrently(db: Path, apply_fn_name: str) -> list[str]:
    barrier = threading.Barrier(N_WORKERS)

    def worker() -> str:
        from logs_analyzer.migrations.runner import apply_metadata_migrations
        from logs_analyzer.migrations_meta import apply_meta_migrations

        conn = sqlite3.connect(str(db), timeout=30)
        try:
            barrier.wait(timeout=30)
            if apply_fn_name == "meta":
                # Même séquence que le boot réel : migrations principales
                # (table sessions) puis migrations meta qui les ALTERent.
                apply_metadata_migrations(conn)
                apply_meta_migrations(conn)
            else:
                apply_metadata_migrations(conn)
            return "ok"
        except Exception as exc:  # assertion lisible côté test
            return f"{type(exc).__name__}: {exc}"
        finally:
            conn.close()

    with ThreadPoolExecutor(max_workers=N_WORKERS) as pool:
        return list(pool.map(lambda _: worker(), range(N_WORKERS)))


def test_meta_migrations_survive_concurrent_boot(tmp_path: Path) -> None:
    db = tmp_path / "metadata.db"
    results = _run_concurrently(db, "meta")
    assert results == ["ok"] * N_WORKERS, results

    from logs_analyzer.migrations_meta import META_MIGRATIONS, current_meta_version

    conn = sqlite3.connect(str(db))
    try:
        assert current_meta_version(conn) == META_MIGRATIONS[-1][0]
        # Chaque version appliquée exactement une fois.
        rows = conn.execute(
            "SELECT version, COUNT(*) FROM _schema_version_meta "
            "GROUP BY version HAVING COUNT(*) > 1"
        ).fetchall()
        assert rows == []
    finally:
        conn.close()


def test_main_sqlite_migrations_survive_concurrent_boot(tmp_path: Path) -> None:
    db = tmp_path / "metadata.db"
    results = _run_concurrently(db, "main")
    assert results == ["ok"] * N_WORKERS, results
