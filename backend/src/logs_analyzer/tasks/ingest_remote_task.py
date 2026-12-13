"""T-B-57 — Celery task : pull une log source distante → ingest_task.

Pipeline d'un tick :

1. Charge la source en clair (déchiffrement Fernet via
   :func:`source_registry.get_decrypted_config`).
2. Dispatch sur le ``kind`` vers le connecteur correspondant. V1
   implémente seulement ``s3`` ; les autres kinds renvoient un dict
   ``{status: "unsupported", kind: ...}`` plutôt que de raise — utile
   pour qu'un opérateur enregistre la source avant que le connecteur
   ne soit câblé (T-B-58 SFTP / GCS / Azure).
3. Pour chaque fichier descendu : crée un Job (kind=ingest, lié à
   ``default_session_id`` ou au ``session_id`` passé en argument), puis
   enqueue :func:`ingest_task` qui se chargera du parsing.
4. Persiste le nouveau cursor via
   :func:`source_registry.update_cursor` (avancé même si certains
   fichiers ont échoué côté download).

La task est manuellement déclenchable (``ingest_remote_task.delay(
source_id=...)``) ou via Celery beat (ajout cron dans
``celery_app.beat_schedule`` quand l'opérateur active le scheduling).
"""

from __future__ import annotations

from contextlib import suppress
from pathlib import Path
from typing import Any, Protocol

import structlog

from logs_analyzer.tasks.celery_app import celery_app

log = structlog.get_logger()


class _PullResultLike(Protocol):
    """Forme commune des PullResult des connecteurs s3/sftp/gcs/az/http."""

    @property
    def files(self) -> list[Path]: ...
    @property
    def new_cursor(self) -> str | None: ...
    @property
    def bytes_downloaded(self) -> int: ...


@celery_app.task(name="logs_analyzer.ingest_remote", bind=True)
def ingest_remote_task(
    self: Any,
    source_id: str,
    session_id: str | None = None,
    mode: str = "append",
) -> dict[str, Any]:
    """Pull une source distante et enqueue 1 ``ingest_task`` par fichier.

    ``session_id`` surcharge le ``default_session_id`` enregistré sur la
    source — utile pour ingérer ad-hoc dans une session différente
    (rejouer un mois dans une session debug, par ex).
    """
    from logs_analyzer import jobs
    from logs_analyzer.config import remote_ingest_dir
    from logs_analyzer.services import source_registry
    from logs_analyzer.tasks.ingest_task import ingest_task

    try:
        source = source_registry.get_source(source_id)
    except source_registry.LogSourceNotFoundError:
        log.warning("ingest_remote.source_not_found", source_id=source_id)
        return {"status": "skipped", "reason": "source_not_found"}

    if not source.enabled:
        log.info("ingest_remote.source_disabled", source_id=source_id)
        return {"status": "skipped", "reason": "disabled"}

    target_session = session_id or source.default_session_id
    if not target_session:
        log.warning("ingest_remote.no_target_session", source_id=source_id)
        return {"status": "skipped", "reason": "no_target_session"}

    try:
        config = source_registry.get_decrypted_config(source_id)
    except Exception as exc:
        source_registry.record_error(source_id, f"decrypt_config: {exc}")
        log.exception("ingest_remote.decrypt_failed", source_id=source_id)
        return {"status": "failed", "error": "decrypt_failed"}

    target_dir = remote_ingest_dir(source_id)

    result: _PullResultLike
    if source.kind == "s3":
        from logs_analyzer.connectors import s3 as s3_connector

        try:
            result = s3_connector.pull_new_objects(
                config,
                cursor=source.cursor,
                target_dir=target_dir,
            )
        except Exception as exc:
            source_registry.record_error(source_id, f"s3_pull: {exc}")
            log.exception("ingest_remote.s3_pull_failed", source_id=source_id)
            return {"status": "failed", "error": "s3_pull_failed"}
    elif source.kind == "sftp":
        from logs_analyzer.connectors import sftp as sftp_connector

        try:
            result = sftp_connector.pull_new_objects(
                config,
                cursor=source.cursor,
                target_dir=target_dir,
            )
        except Exception as exc:
            source_registry.record_error(source_id, f"sftp_pull: {exc}")
            log.exception("ingest_remote.sftp_pull_failed", source_id=source_id)
            return {"status": "failed", "error": "sftp_pull_failed"}
    elif source.kind == "gcs":
        from logs_analyzer.connectors import gcs as gcs_connector

        try:
            result = gcs_connector.pull_new_objects(
                config,
                cursor=source.cursor,
                target_dir=target_dir,
            )
        except Exception as exc:
            source_registry.record_error(source_id, f"gcs_pull: {exc}")
            log.exception("ingest_remote.gcs_pull_failed", source_id=source_id)
            return {"status": "failed", "error": "gcs_pull_failed"}
    elif source.kind == "az":
        from logs_analyzer.connectors import az as az_connector

        try:
            result = az_connector.pull_new_objects(
                config,
                cursor=source.cursor,
                target_dir=target_dir,
            )
        except Exception as exc:
            source_registry.record_error(source_id, f"az_pull: {exc}")
            log.exception("ingest_remote.az_pull_failed", source_id=source_id)
            return {"status": "failed", "error": "az_pull_failed"}
    elif source.kind in ("http", "cloudflare_logpush"):
        from logs_analyzer.connectors import http as http_connector

        try:
            result = http_connector.pull_new_objects(
                config,
                cursor=source.cursor,
                target_dir=target_dir,
            )
        except Exception as exc:
            source_registry.record_error(source_id, f"http_pull: {exc}")
            log.exception("ingest_remote.http_pull_failed", source_id=source_id)
            return {"status": "failed", "error": "http_pull_failed"}
    else:
        # Kinds enregistrables mais pas encore câblés. On ne raise pas →
        # un opérateur peut créer la source en avance de phase.
        log.info("ingest_remote.unsupported_kind", source_id=source_id, kind=source.kind)
        return {"status": "unsupported", "kind": source.kind}

    enqueued = 0
    for local_path in result.files:
        job = jobs.create_job(
            session_id=target_session,
            kind="ingest",
            file_name=local_path.name,
            file_path=str(local_path),
        )
        # Best-effort : si Redis est down, le ``ingest_task`` reste en
        # state=queued et un opérateur peut le relancer via /jobs/{id}.
        with suppress(Exception):
            ingest_task.delay(job.id, mode=mode)
        enqueued += 1

    # Cursor avancé même si 0 fichier ingéré (connecteur a peut-être listé
    # des keys non matching le suffix). Sinon on tourne en boucle sur
    # les mêmes objets.
    if result.new_cursor != source.cursor:
        source_registry.update_cursor(source_id, result.new_cursor)

    summary = {
        "status": "done",
        "source_id": source_id,
        "session_id": target_session,
        "files_pulled": len(result.files),
        "bytes_downloaded": result.bytes_downloaded,
        "jobs_enqueued": enqueued,
        "new_cursor": result.new_cursor,
    }
    log.info("ingest_remote.done", **summary)
    return summary
