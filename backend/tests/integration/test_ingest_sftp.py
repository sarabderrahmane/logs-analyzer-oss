"""T-B-58 — Ingestion SFTP via ``ingest_remote_task`` + serveur paramiko en process.

Acceptance criterion : "3 fichiers SFTP → pull + ingest".

On démarre un mini-serveur SFTP paramiko *in-process* qui sert un
répertoire temporaire. Évite la dépendance Docker en CI / Windows.
Le serveur supporte password auth uniquement (suffit pour le test).

L'implémentation est volontairement minimale : on hérite de
``SFTPServerInterface`` et on proxie ``list_folder`` / ``stat`` / ``open``
vers le système de fichiers local, en chroot sous ``root_dir``.
"""

from __future__ import annotations

import contextlib
import os
import socket
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import paramiko
import pytest

from logs_analyzer import metadata
from logs_analyzer.services import source_registry
from logs_analyzer.services.secret_box import generate_key

# ---------------------------------------------------------------------------
# In-process SFTP server (paramiko)
# ---------------------------------------------------------------------------


class _SFTPServer(paramiko.SFTPServerInterface):
    """Proxie read-only vers ``root_dir`` du contexte de transport."""

    ROOT_DIR: Path = Path()  # injecté par la fixture
    USERNAME: str = "user"
    PASSWORD: str = "pass"

    def _abs(self, path: str) -> Path:
        # Chroot naïf : strip ``/`` initial, joint à ROOT_DIR, refuse les
        # remontées par ``..``. Suffisant pour les tests, pas pour la prod.
        rel = path.lstrip("/")
        if ".." in Path(rel).parts:
            raise PermissionError("path traversal")
        return self.ROOT_DIR / rel

    def list_folder(self, path: str) -> list[paramiko.SFTPAttributes]:
        try:
            entries = []
            for name in os.listdir(self._abs(path)):
                full = self._abs(path) / name
                attr = paramiko.SFTPAttributes.from_stat(full.stat())
                attr.filename = name
                entries.append(attr)
            return entries
        except OSError:
            return paramiko.SFTP_NO_SUCH_FILE  # type: ignore[return-value]

    def stat(self, path: str) -> paramiko.SFTPAttributes:
        return paramiko.SFTPAttributes.from_stat(self._abs(path).stat())

    def lstat(self, path: str) -> paramiko.SFTPAttributes:
        return paramiko.SFTPAttributes.from_stat(self._abs(path).lstat())

    def open(self, path: str, flags: int, attr: Any) -> paramiko.SFTPHandle:
        abs_path = self._abs(path)
        if flags & os.O_WRONLY:
            return paramiko.SFTP_PERMISSION_DENIED  # type: ignore[return-value]
        f = abs_path.open("rb")
        handle = paramiko.SFTPHandle(flags)
        handle.readfile = f  # type: ignore[attr-defined]
        return handle


class _AuthServer(paramiko.ServerInterface):
    USERNAME: str = "user"
    PASSWORD: str = "pass"

    def __init__(self) -> None:
        self.event = threading.Event()

    def check_auth_password(self, username: str, password: str) -> int:
        if username == self.USERNAME and password == self.PASSWORD:
            return paramiko.AUTH_SUCCESSFUL
        return paramiko.AUTH_FAILED

    def check_channel_request(self, kind: str, chanid: int) -> int:
        if kind == "session":
            return paramiko.OPEN_SUCCEEDED
        return paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

    def get_allowed_auths(self, username: str) -> str:
        return "password"


@pytest.fixture
def sftp_server(tmp_path: Path) -> Iterator[tuple[str, int, Path]]:
    """Démarre un serveur SFTP paramiko sur 127.0.0.1:random_port servant
    ``root_dir = tmp_path/"sftp_root"`` en read-only. Yields
    ``(host, port, root_dir)``. Stoppe le thread en sortie."""
    root_dir = tmp_path / "sftp_root"
    root_dir.mkdir()
    _SFTPServer.ROOT_DIR = root_dir

    host_key = paramiko.RSAKey.generate(2048)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    host, port = sock.getsockname()
    stop_event = threading.Event()
    threads: list[threading.Thread] = []
    transports: list[Any] = []
    client_socks: list[socket.socket] = []

    def _serve_loop() -> None:
        sock.settimeout(0.5)
        while not stop_event.is_set():
            try:
                client_sock, _addr = sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            client_socks.append(client_sock)

            def _serve_client(csock: socket.socket) -> None:
                transport = paramiko.Transport(csock)
                transports.append(transport)
                transport.add_server_key(host_key)
                transport.set_subsystem_handler("sftp", paramiko.SFTPServer, _SFTPServer)
                try:
                    transport.start_server(server=_AuthServer())
                    # Bloque jusqu'à ce que le client ferme la connexion.
                    while transport.is_active() and not stop_event.is_set():
                        stop_event.wait(0.5)
                finally:
                    transport.close()

            t = threading.Thread(target=_serve_client, args=(client_sock,), daemon=True)
            t.start()
            threads.append(t)

    server_thread = threading.Thread(target=_serve_loop, daemon=True)
    server_thread.start()
    try:
        yield host, port, root_dir
    finally:
        # Ordre de teardown crucial pour ne pas laisser de socket / event
        # loop pendre — ça ferait un ResourceWarning qu'un test ultérieur
        # ramasse (avec ``filterwarnings = ['error']`` → fail aléatoire).
        stop_event.set()
        for transport in transports:
            with contextlib.suppress(Exception):
                transport.close()
        for cs in client_socks:
            with contextlib.suppress(OSError):
                cs.close()
        with contextlib.suppress(OSError):
            sock.close()
        # Attendre que tous les threads (loop + clients) finissent leurs
        # finally pour fermer les sockets/transports avant que GC ne fire
        # un ResourceWarning sur le test suivant.
        server_thread.join(timeout=5)
        for t in threads:
            t.join(timeout=2)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.fixture
def _encryption_key(monkeypatch: pytest.MonkeyPatch, tmp_data_dir: Path) -> str:
    from logs_analyzer import config as config_mod

    key = generate_key()
    monkeypatch.setenv("LOG_SOURCES_ENCRYPTION_KEY", key)
    config_mod.get_settings.cache_clear()
    return key


def _read_fixture(logs_fixtures_dir: Path, name: str) -> bytes:
    return (logs_fixtures_dir / name).read_bytes()


def test_ingest_remote_task_pulls_3_files_from_sftp(
    tmp_data_dir: Path,
    _encryption_key: str,
    logs_fixtures_dir: Path,
    sftp_server: tuple[str, int, Path],
) -> None:
    """Acceptance T-B-58 : 3 fichiers servis par SFTP → 3 jobs ingest."""
    host, port, root_dir = sftp_server
    payload = _read_fixture(logs_fixtures_dir, "apache_combined_sample.log")
    for name in ("access-20260520.log", "access-20260521.log", "access-20260522.log"):
        (root_dir / name).write_bytes(payload)

    sess = metadata.create_session(label="sftp-test", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="sftp",
        name="test sftp",
        config={
            "host": host,
            "port": port,
            "username": "user",
            "password": "pass",
            "remote_path": "/",
            "suffix": ".log",
        },
        default_session_id=sess.id,
    )

    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    result = ingest_remote_task(source.id)

    assert result["status"] == "done", result
    assert result["files_pulled"] == 3
    assert result["jobs_enqueued"] == 3
    assert result["bytes_downloaded"] > 0

    from logs_analyzer.storage import session_db_connection

    with session_db_connection(sess.id, read_only=True) as conn:
        count = conn.execute("SELECT COUNT(*) FROM log_hits").fetchone()[0]
    assert count > 0, "no hits ingested from SFTP files"

    # Cursor = dernier filename lex order.
    fresh = source_registry.get_source(source.id)
    assert fresh.cursor == "access-20260522.log"

    # Second tick = pas de nouveau fichier.
    result2 = ingest_remote_task(source.id)
    assert result2["files_pulled"] == 0


def test_ingest_remote_task_sftp_delta_picks_up_new_file(
    tmp_data_dir: Path,
    _encryption_key: str,
    logs_fixtures_dir: Path,
    sftp_server: tuple[str, int, Path],
) -> None:
    """Tick 1 : 2 fichiers. Tick 2 après ajout d'un 3ème : seul le nouveau
    est téléchargé (cursor delta)."""
    host, port, root_dir = sftp_server
    payload = _read_fixture(logs_fixtures_dir, "apache_combined_sample.log")
    for name in ("a.log", "b.log"):
        (root_dir / name).write_bytes(payload)

    sess = metadata.create_session(label="sftp-delta", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="sftp",
        name="delta",
        config={
            "host": host,
            "port": port,
            "username": "user",
            "password": "pass",
            "remote_path": "/",
            "suffix": ".log",
        },
        default_session_id=sess.id,
    )

    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    r1 = ingest_remote_task(source.id)
    assert r1["files_pulled"] == 2

    # Ajoute un nouveau fichier lex > "b.log"
    (root_dir / "c.log").write_bytes(payload)
    r2 = ingest_remote_task(source.id)
    assert r2["files_pulled"] == 1
    assert r2["new_cursor"] == "c.log"


def test_sftp_auth_failure_records_error(
    tmp_data_dir: Path,
    _encryption_key: str,
    sftp_server: tuple[str, int, Path],
) -> None:
    """Bad password → record_error + cursor inchangé."""
    host, port, _root = sftp_server

    sess = metadata.create_session(label="sftp-auth", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="sftp",
        name="bad-auth",
        config={
            "host": host,
            "port": port,
            "username": "user",
            "password": "wrong-password",
            "remote_path": "/",
        },
        default_session_id=sess.id,
    )

    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    result = ingest_remote_task(source.id)
    assert result == {"status": "failed", "error": "sftp_pull_failed"}

    fresh = source_registry.get_source(source.id)
    assert fresh.last_error is not None
    assert fresh.cursor is None  # pas avancé


def test_sftp_config_requires_password_or_key(
    tmp_data_dir: Path,
    _encryption_key: str,
) -> None:
    """Config sans password ni clé → ValueError au pull (avant la connexion
    réseau)."""
    sess = metadata.create_session(label="sftp-validate", site_url="https://example.com")
    source = source_registry.create_source(
        project_id="proj-test",
        kind="sftp",
        name="no-auth",
        config={"host": "ignored", "port": 22, "username": "x"},
        default_session_id=sess.id,
    )
    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    result = ingest_remote_task(source.id)
    assert result == {"status": "failed", "error": "sftp_pull_failed"}
    assert source_registry.get_source(source.id).last_error is not None
