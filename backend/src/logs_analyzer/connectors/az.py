"""T-B-57 phase 4 — Connecteur Azure Blob Storage (azure-storage-blob).

Config attendue (dict en clair, déchiffré par
:mod:`services.source_registry`) :

- ``container`` (str, requis) : nom du container Azure.
- ``account_url`` (str) + ``account_key`` (str) **OU**
  ``connection_string`` (str) : credentials. Le SAS token est passable
  via ``sas_token`` en alternative à ``account_key``.
- ``prefix`` (str, défaut ``""``) : filtre côté ``list_blobs``.
- ``suffix`` (str, défaut ``""``) : filtre Python (l'API list_blobs ne
  filtre que par préfixe).
- ``max_files_per_run`` (int, défaut 100).

Cursor : dernier ``blob.name`` lex traité. Azure ``list_blobs`` rend
les blobs par ordre lexicographique de nom, on filtre ``> cursor``
côté Python (pas de ``start_after`` natif côté SDK comme GCS/S3).
Stratégie d'avance du cursor identique aux autres connecteurs :
le cursor monte jusqu'au dernier nom listé même si suffix ne match
pas / download échoue.
"""

from __future__ import annotations

import contextlib
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import structlog

log = structlog.get_logger()
# azure-* est très bavard à INFO ; on le calme à WARNING.
logging.getLogger("azure").setLevel(logging.WARNING)


@dataclass(frozen=True)
class PullResult:
    files: list[Path]
    new_cursor: str | None
    bytes_downloaded: int


def _build_client(config: dict[str, Any]) -> Any:
    """Crée un ``BlobServiceClient`` depuis connection_string OU
    (account_url + credential)."""
    from azure.storage.blob import BlobServiceClient

    if config.get("connection_string"):
        return BlobServiceClient.from_connection_string(config["connection_string"])
    account_url = config.get("account_url")
    if not account_url:
        raise ValueError(
            "Azure config: provide either 'connection_string' or 'account_url' "
            "(+ 'account_key' or 'sas_token')"
        )
    credential: Any = config.get("account_key") or config.get("sas_token")
    return BlobServiceClient(account_url=account_url, credential=credential)


def pull_new_objects(
    config: dict[str, Any],
    *,
    cursor: str | None,
    target_dir: Path,
) -> PullResult:
    container = config.get("container")
    if not container:
        raise ValueError("Azure config missing required field: container")
    prefix = config.get("prefix") or ""
    suffix = config.get("suffix") or ""
    max_files = int(config.get("max_files_per_run") or 100)
    target_dir.mkdir(parents=True, exist_ok=True)

    service = _build_client(config)
    container_client = service.get_container_client(container)

    # list_blobs rend un iterable de BlobProperties ; on materialise pour
    # pouvoir trier et borner. Le risque mémoire est borné par le SDK
    # (pagination interne) + ``max_files`` côté nous.
    blobs = list(container_client.list_blobs(name_starts_with=prefix))
    blobs.sort(key=lambda b: b.name)
    if cursor:
        blobs = [b for b in blobs if b.name > cursor]
    log.info(
        "az_connector.list_blobs",
        container=container,
        prefix=prefix,
        cursor_in=cursor,
        listed=len(blobs),
    )

    files: list[Path] = []
    bytes_total = 0
    new_cursor = cursor

    for blob in blobs[:max_files]:
        new_cursor = blob.name
        if suffix and not blob.name.endswith(suffix):
            continue
        safe_name = blob.name.replace("/", "__")
        dest = target_dir / safe_name
        try:
            stream = container_client.download_blob(blob.name)
            with dest.open("wb") as fh:
                stream.readinto(fh)
        except Exception as exc:
            log.warning(
                "az_connector.download_failed",
                container=container,
                blob=blob.name,
                error=str(exc),
            )
            continue
        with contextlib.suppress(OSError):
            bytes_total += dest.stat().st_size
        files.append(dest)

    return PullResult(files=files, new_cursor=new_cursor, bytes_downloaded=bytes_total)
