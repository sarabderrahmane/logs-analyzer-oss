"""T-B-57 phase 2 — Connecteur Google Cloud Storage (google-cloud-storage).

Config attendue (dict en clair, déchiffré par
:mod:`services.source_registry`) :

- ``bucket`` (str, requis) : nom du bucket GCS.
- ``prefix`` (str, défaut ``""``) : filtre côté list_blobs.
- ``service_account_json`` (dict, optionnel) : JSON SA inline. Sans cette
  clé, le client retombe sur ADC (env var
  ``GOOGLE_APPLICATION_CREDENTIALS`` ou metadata server GKE/GCE) — utile
  quand le worker tourne sur GCP avec une Workload Identity.
- ``project`` (str, optionnel) : projet GCP. Inféré du SA JSON sinon.
- ``suffix`` (str, défaut ``""``) : filtre Python (GCS n'a pas de glob).
- ``max_files_per_run`` (int, défaut 100).

Cursor : dernier ``blob.name`` lexicographique traité. GCS retourne les
blobs par ordre lexicographique de nom et accepte ``start_offset``
(exclusif) sur ``list_blobs`` — même contrat que S3 ``StartAfter``.
Stratégie d'avance du cursor : monte jusqu'au dernier nom listé même si
suffix ne match pas / download a échoué, pour ne pas boucler sur des
blobs cassés.
"""

from __future__ import annotations

import contextlib
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import structlog

log = structlog.get_logger()
# google-api-core est très bavard. On le calme à WARNING.
logging.getLogger("google").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)


@dataclass(frozen=True)
class PullResult:
    files: list[Path]
    new_cursor: str | None
    bytes_downloaded: int


def _build_client(config: dict[str, Any]) -> Any:
    """Crée un client GCS depuis un SA inline ou via ADC."""
    from google.cloud import storage

    sa_info = config.get("service_account_json")
    project = config.get("project")
    if sa_info:
        if not isinstance(sa_info, dict):
            raise ValueError("service_account_json must be a JSON object (dict)")
        return storage.Client.from_service_account_info(sa_info, project=project)
    # ADC fallback.
    return storage.Client(project=project)


def pull_new_objects(
    config: dict[str, Any],
    *,
    cursor: str | None,
    target_dir: Path,
) -> PullResult:
    bucket_name = config.get("bucket")
    if not bucket_name:
        raise ValueError("GCS config missing required field: bucket")
    prefix = config.get("prefix") or ""
    suffix = config.get("suffix") or ""
    max_files = int(config.get("max_files_per_run") or 100)
    target_dir.mkdir(parents=True, exist_ok=True)

    client = _build_client(config)
    bucket = client.bucket(bucket_name)

    # ``start_offset`` est exclusif côté GCS (≥), donc on appendd un
    # ``\x00`` pour exclure le cursor lui-même quand il existe. Sans
    # ça, GCS rendrait le cursor courant en première position. C'est
    # l'inverse de S3 StartAfter (lui exclusif natif).
    list_kwargs: dict[str, Any] = {"prefix": prefix, "max_results": max(max_files, 1)}
    if cursor:
        list_kwargs["start_offset"] = cursor + "\x00"

    blobs = list(bucket.list_blobs(**list_kwargs))
    log.info(
        "gcs_connector.list_objects",
        bucket=bucket_name,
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
            blob.download_to_filename(str(dest))
        except Exception as exc:
            log.warning(
                "gcs_connector.download_failed",
                bucket=bucket_name,
                blob=blob.name,
                error=str(exc),
            )
            continue
        with contextlib.suppress(OSError):
            bytes_total += dest.stat().st_size
        files.append(dest)

    return PullResult(files=files, new_cursor=new_cursor, bytes_downloaded=bytes_total)
