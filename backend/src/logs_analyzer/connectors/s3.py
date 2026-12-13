"""T-B-57 — Connecteur S3 (boto3).

Config attendue (dict en clair, déchiffré par
:mod:`services.source_registry`) :

- ``bucket`` (str, requis) : nom du bucket.
- ``prefix`` (str, défaut ``""``) : clé prefix à filtrer côté ListObjects.
- ``aws_access_key_id``, ``aws_secret_access_key`` (str) : credentials.
  Optionnels — si absents, boto3 retombe sur les credentials par défaut
  (env vars, instance profile, ~/.aws/credentials).
- ``aws_session_token`` (str, optionnel) : pour les rôles temporaires.
- ``region`` (str, défaut ``us-east-1``).
- ``endpoint_url`` (str, optionnel) : surcharge pour MinIO / R2 / B2 /
  moto en tests. Si fourni, force ``addressing_style=path`` (les
  S3-compatibles n'aiment pas le virtual-hosted style).
- ``suffix`` (str, défaut ``""``) : filtre additionnel sur l'extension
  côté Python (S3 n'a pas de glob côté ListObjects). Ex. ``".log.gz"``.
- ``max_files_per_run`` (int, défaut 100) : plafond best-effort par tick.

Pourquoi boto3 et pas fsspec ? boto3 est *de facto* la dépendance la
plus stable pour S3 et S3-compatibles, et le scope V1 est S3 seul
(GCS / Azure arriveront avec leurs SDK respectifs ou via fsspec — la
prochaine décision dépendra du connecteur SFTP qui partage peu).

Cursor : on stocke le **dernier** ``key`` (lexicographique) traité.
ListObjects renvoyant les keys par ordre lexicographique côté S3, on
peut utiliser ``StartAfter`` pour ne lister que les keys postérieures
au cursor — économise les appels API quand le bucket grossit.
"""

from __future__ import annotations

import contextlib
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import structlog

log = structlog.get_logger()
# boto3 est très bavard à INFO ; on le calme à WARNING.
logging.getLogger("botocore").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)


@dataclass(frozen=True)
class PullResult:
    """Résultat d'un pull S3."""

    files: list[Path]
    new_cursor: str | None
    """Dernier key listé. ``None`` = pull vide, on garde le cursor d'avant."""

    bytes_downloaded: int


def _build_client(config: dict[str, Any]) -> Any:
    """Crée un client boto3 S3 à partir d'un dict de config en clair."""
    import boto3

    kwargs: dict[str, Any] = {
        "region_name": config.get("region") or "us-east-1",
    }
    if config.get("aws_access_key_id"):
        kwargs["aws_access_key_id"] = config["aws_access_key_id"]
    if config.get("aws_secret_access_key"):
        kwargs["aws_secret_access_key"] = config["aws_secret_access_key"]
    if config.get("aws_session_token"):
        kwargs["aws_session_token"] = config["aws_session_token"]
    if config.get("endpoint_url"):
        kwargs["endpoint_url"] = config["endpoint_url"]
        # Path-style addressing pour MinIO / R2 / moto.
        from botocore.config import Config as BotoConfig

        kwargs["config"] = BotoConfig(s3={"addressing_style": "path"})
    return boto3.client("s3", **kwargs)


def pull_new_objects(
    config: dict[str, Any],
    *,
    cursor: str | None,
    target_dir: Path,
) -> PullResult:
    """Liste puis télécharge les objets postérieurs au ``cursor`` dans
    ``target_dir``. Retourne :class:`PullResult`.

    ``cursor`` est le dernier key traité au tick précédent ; on passe
    ``StartAfter=cursor`` à ListObjectsV2 pour ne pas re-lister les keys
    déjà ingérées.

    Le téléchargement est séquentiel et best-effort : un fichier qui
    échoue à descendre est loggé et skippé — on ne casse pas le tick
    pour autant. Le cursor avance jusqu'à la dernière key vue *même si
    elle a échoué* — sinon le tick suivant retomberait sur la même clé
    cassée en boucle.
    """
    bucket = config.get("bucket")
    if not bucket:
        raise ValueError("S3 config missing required field: bucket")
    prefix = config.get("prefix") or ""
    suffix = config.get("suffix") or ""
    max_files = int(config.get("max_files_per_run") or 100)

    client = _build_client(config)
    target_dir.mkdir(parents=True, exist_ok=True)

    list_kwargs: dict[str, Any] = {
        "Bucket": bucket,
        "Prefix": prefix,
        "MaxKeys": max(max_files, 1),
    }
    if cursor:
        # StartAfter est exclusif : si la dernière key traitée était
        # ``a/2025-05/access.log.gz``, on liste à partir de la suivante.
        list_kwargs["StartAfter"] = cursor

    response = client.list_objects_v2(**list_kwargs)
    contents = response.get("Contents") or []
    log.info(
        "s3_connector.list_objects",
        bucket=bucket,
        prefix=prefix,
        cursor_in=cursor,
        listed=len(contents),
    )

    files: list[Path] = []
    bytes_total = 0
    new_cursor = cursor

    for obj in contents[:max_files]:
        key = obj["Key"]
        new_cursor = key  # avance même si suffix ne matche pas → évite la boucle
        if suffix and not key.endswith(suffix):
            continue
        # Nom local plat — on remplace les ``/`` par ``__`` pour éviter
        # qu'un attaquant qui contrôle les keys puisse pondre des
        # ``../../etc/passwd`` (S3 keys arbitraires).
        safe_name = key.replace("/", "__")
        dest = target_dir / safe_name
        try:
            client.download_file(bucket, key, str(dest))
        except Exception as exc:
            log.warning(
                "s3_connector.download_failed",
                bucket=bucket,
                key=key,
                error=str(exc),
            )
            continue
        with contextlib.suppress(OSError):
            bytes_total += dest.stat().st_size
        files.append(dest)

    return PullResult(files=files, new_cursor=new_cursor, bytes_downloaded=bytes_total)
