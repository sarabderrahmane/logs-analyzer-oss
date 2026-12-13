"""Verrou inter-processus pour l'application des migrations SQLite.

Bug attrapé par le smoke test prod (audit P0.1/P1.8) : les 4 workers
gunicorn appliquent les migrations metadata en concurrence au premier
boot → deux workers voient la même version absente, appliquent le même
``INSERT INTO _schema_version*`` → ``sqlite3.IntegrityError: UNIQUE
constraint failed`` → worker exit code 3 → conteneur unhealthy.

Une transaction SQLite englobante ne suffit pas : les modules de
migration utilisent ``conn.executescript()``, qui committe implicitement
la transaction en cours (sémantique legacy du module sqlite3). On
sérialise donc au niveau OS avec un verrou fichier bloquant, libéré
automatiquement à la mort du process (pas de lock zombie après un kill) :

- POSIX : ``fcntl.flock`` (conteneurs prod, CI Linux) ;
- Windows : ``msvcrt.locking`` en boucle (dev local).

Le perdant attend, puis relit la version courante et ne voit plus rien
à appliquer.
"""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

_LOCK_TIMEOUT_S = 120.0


@contextmanager
def migration_lock(db_path: Path | str) -> Iterator[None]:
    """Sérialise les migrations sur ``<db>.migrations.lock`` (bloquant)."""
    lock_path = Path(str(db_path) + ".migrations.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR)
    try:
        if sys.platform == "win32":
            _acquire_windows(fd)
        else:
            _acquire_posix(fd)
        yield
    finally:
        try:
            if sys.platform == "win32":
                import msvcrt

                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)  # type: ignore[attr-defined,unused-ignore]
        finally:
            # POSIX : flock est libéré par le close. Windows : unlock fait
            # au-dessus, le close nettoie le descripteur dans tous les cas.
            os.close(fd)


def _acquire_posix(fd: int) -> None:
    # mypy vérifie sur la plateforme courante (win32 en dev) où le module
    # fcntl n'expose pas ces attributs — d'où les ignores ciblés.
    import fcntl

    # flock bloquant : pas de timeout nécessaire, le holder est un autre
    # worker du même boot qui applique des DDL (secondes, pas minutes) et
    # le verrou disparaît avec le process en cas de crash.
    fcntl.flock(fd, fcntl.LOCK_EX)  # type: ignore[attr-defined,unused-ignore]


def _acquire_windows(fd: int) -> None:
    import msvcrt

    deadline = time.monotonic() + _LOCK_TIMEOUT_S
    while True:
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            # LK_LOCK réessaie ~10x sur 10s puis lève OSError — on boucle
            # jusqu'à la deadline pour un comportement bloquant homogène.
            msvcrt.locking(fd, msvcrt.LK_LOCK, 1)  # type: ignore[attr-defined,unused-ignore]
            return
        except OSError:
            if time.monotonic() >= deadline:
                raise TimeoutError(f"migration lock non acquis après {_LOCK_TIMEOUT_S}s") from None
