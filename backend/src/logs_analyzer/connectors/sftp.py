"""T-B-58 — Connecteur SFTP (paramiko).

Config attendue (dict en clair, déchiffré par
:mod:`services.source_registry`) :

- ``host`` (str, requis), ``port`` (int, défaut 22).
- ``username`` (str, requis).
- ``password`` (str, optionnel) **OU** ``private_key_pem`` (str, PEM
  multi-lignes — supporté : RSA, ED25519, ECDSA via ``paramiko.PKey``).
  Exactement un des deux est requis.
- ``private_key_passphrase`` (str, optionnel) : passphrase si la clé
  est chiffrée.
- ``remote_path`` (str, défaut ``"."``) : répertoire distant à lister.
  Pas de glob côté SFTP ; on filtre par ``suffix`` côté Python.
- ``suffix`` (str, défaut ``""``) : ex. ``".log.gz"``.
- ``host_key_sha256`` (str, optionnel) : pin de l'hôte (fingerprint
  SHA-256 hex du host key). Si fourni, on rejette toute connexion à un
  hôte qui présente une autre clé — protège contre les MITM.
- ``max_files_per_run`` (int, défaut 100).

Cursor : dernier filename listé (lex order). On utilise
``listdir_attr`` + tri ascendant côté client ; SFTP ne renvoie pas
les entrées dans un ordre garanti. Pour les patterns courants
``access-{date}.log.gz``, le tri lexicographique donne l'ordre
chronologique recherché.

Sécurité : si ``host_key_sha256`` n'est pas fourni, on log un warning
mais on n'échoue pas — V1 privilégie la facilité d'usage (les SFTP
internes sont souvent non-pinned). À durcir si l'opérateur expose
publiquement.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import logging
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import structlog

log = structlog.get_logger()
# paramiko log à INFO sur chaque connexion = bruyant. On calme à WARNING.
logging.getLogger("paramiko").setLevel(logging.WARNING)


@dataclass(frozen=True)
class PullResult:
    files: list[Path]
    new_cursor: str | None
    bytes_downloaded: int


def _load_private_key(pem: str, passphrase: str | None) -> Any:
    """Charge une clé PEM en essayant RSA → ED25519 → ECDSA. paramiko
    n'expose pas de helper *unified* qui devine le type avant ≥ 3.5 ;
    on fallback manuellement pour rester compatible avec les déploiements
    pinned à 3.x."""
    import paramiko

    buf = io.StringIO(pem)
    for loader in (
        paramiko.RSAKey.from_private_key,
        paramiko.Ed25519Key.from_private_key,
        paramiko.ECDSAKey.from_private_key,
    ):
        buf.seek(0)
        try:
            return loader(buf, password=passphrase)
        except paramiko.SSHException:
            continue
    raise ValueError("private_key_pem could not be parsed as RSA/Ed25519/ECDSA")


def _verify_host_key(transport: Any, expected_sha256: str | None) -> None:
    """Compare le SHA-256 hex du host key reçu au pin attendu. Lève si
    mismatch. ``None`` = pas de pin → warning seulement."""
    remote_key = transport.get_remote_server_key()
    digest = hashlib.sha256(remote_key.asbytes()).hexdigest()
    if expected_sha256 is None:
        log.warning(
            "sftp_connector.host_key_not_pinned",
            algo=remote_key.get_name(),
            sha256=digest,
        )
        return
    if digest.lower() != expected_sha256.lower():
        raise ConnectionError(f"SFTP host key mismatch: expected {expected_sha256}, got {digest}")


def _connect(config: dict[str, Any]) -> tuple[Any, Any]:
    """Retourne ``(transport, sftp_client)``. À fermer par le caller via
    ``transport.close()``."""
    import paramiko

    host = config.get("host")
    if not host:
        raise ValueError("SFTP config missing required field: host")
    port = int(config.get("port") or 22)
    username = config.get("username")
    if not username:
        raise ValueError("SFTP config missing required field: username")
    password = config.get("password")
    pkey_pem = config.get("private_key_pem")
    if not (password or pkey_pem):
        raise ValueError("SFTP config requires either password or private_key_pem")

    transport = paramiko.Transport((host, port))
    transport.start_client(timeout=15)
    _verify_host_key(transport, config.get("host_key_sha256"))

    if pkey_pem:
        pkey = _load_private_key(pkey_pem, config.get("private_key_passphrase"))
        transport.auth_publickey(username, pkey)
    else:
        transport.auth_password(username, password)

    client = paramiko.SFTPClient.from_transport(transport)
    if client is None:
        transport.close()
        raise ConnectionError("failed to open SFTP channel")
    return transport, client


def pull_new_objects(
    config: dict[str, Any],
    *,
    cursor: str | None,
    target_dir: Path,
) -> PullResult:
    """Liste ``remote_path``, filtre par ``suffix`` et cursor, télécharge
    les nouveaux fichiers dans ``target_dir``. Le cursor avance jusqu'au
    dernier filename vu, même si le suffix ne match pas et même si un
    download échoue (évite la boucle infinie sur un fichier cassé)."""
    remote_path = config.get("remote_path") or "."
    suffix = config.get("suffix") or ""
    max_files = int(config.get("max_files_per_run") or 100)
    target_dir.mkdir(parents=True, exist_ok=True)

    transport, client = _connect(config)
    try:
        try:
            entries = client.listdir_attr(remote_path)
        except Exception as exc:
            raise ConnectionError(f"SFTP listdir {remote_path!r} failed: {exc}") from exc
        # Filtre fichiers réguliers + tri lex ASC pour avoir un cursor stable.
        regular = [
            e for e in entries if e.filename and e.st_mode is not None and stat.S_ISREG(e.st_mode)
        ]
        regular.sort(key=lambda e: e.filename)

        # Skippe tout ce qui est <= cursor (cursor = dernier filename traité).
        if cursor:
            regular = [e for e in regular if e.filename > cursor]

        files: list[Path] = []
        bytes_total = 0
        new_cursor = cursor

        for entry in regular[:max_files]:
            new_cursor = entry.filename
            if suffix and not entry.filename.endswith(suffix):
                continue
            safe_name = entry.filename.replace("/", "__").replace("\\", "__")
            dest = target_dir / safe_name
            remote_full = remote_path.rstrip("/") + "/" + entry.filename
            try:
                client.get(remote_full, str(dest))
            except Exception as exc:
                log.warning(
                    "sftp_connector.download_failed",
                    remote=remote_full,
                    error=str(exc),
                )
                continue
            with contextlib.suppress(OSError):
                bytes_total += dest.stat().st_size
            files.append(dest)

        log.info(
            "sftp_connector.pull_done",
            remote_path=remote_path,
            listed=len(entries),
            downloaded=len(files),
            new_cursor=new_cursor,
        )
        return PullResult(files=files, new_cursor=new_cursor, bytes_downloaded=bytes_total)
    finally:
        with contextlib.suppress(Exception):
            client.close()
        with contextlib.suppress(Exception):
            transport.close()


def fingerprint_sha256(key_bytes: bytes) -> str:
    """Helper pour les opérateurs : ``base64`` (style ssh-keygen ``SHA256:``)
    → hex SHA-256. Évite qu'un humain colle directement la sortie de
    ``ssh-keyscan -t ed25519 host | ssh-keygen -lf -`` (qui est en base64)
    dans la config ``host_key_sha256`` qui attend du hex."""
    if key_bytes.startswith(b"SHA256:"):
        key_bytes = base64.b64decode(key_bytes[len(b"SHA256:") :] + b"==")
        return key_bytes.hex()
    return hashlib.sha256(key_bytes).hexdigest()
