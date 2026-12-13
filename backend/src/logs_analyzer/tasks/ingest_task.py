"""T-B-10 — Task Celery `ingest_task`.

Pipeline :
1. Récupère le Job en SQLite (state=queued).
2. Marque state=running.
3. Si le fichier est une archive (.zip / .rar) → extrait les membres logs
   dans un répertoire temporaire puis ingest chaque fichier sequentiellement
   (1er fichier en mode user, suivants en mode=append). Sinon → ingest direct.
4. Met à jour progress_pct toutes les 5000 hits via `update_job`.
5. À la fin : state=done + supprime le tempfile / temp dir.
6. En cas d'exception : state=failed + error tronqué 1KB.

Note : la task est sync (Celery prefork ne supporte pas async natif).
``_run_coroutine_blocking`` gère les deux cas : worker Celery prod
(pas de loop → ``asyncio.run`` direct) et mode eager test (déjà dans
un loop FastAPI → exécution dans un thread isolé pour ne pas violer
l'invariant "un seul loop par thread").
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import tempfile
from collections.abc import Coroutine
from pathlib import Path
from typing import Any

import structlog

from logs_analyzer import jobs, metadata
from logs_analyzer.config import get_settings
from logs_analyzer.services.archive_extract import (
    ArchiveError,
    cleanup_dir,
    extract_archive,
    is_archive,
)
from logs_analyzer.tasks.celery_app import celery_app

log = structlog.get_logger()


def _run_coroutine_blocking[T](coro: Coroutine[Any, Any, T]) -> T:
    """Exécute une coroutine de manière bloquante.

    - Worker Celery prod : pas d'event loop → ``asyncio.run`` direct.
    - Mode eager test : on est dans le loop FastAPI/pytest →
      ``asyncio.run`` dans un thread dédié (un loop par thread).
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    # Already in a loop → run in worker thread
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
        return ex.submit(asyncio.run, coro).result()


@celery_app.task(name="logs_analyzer.ingest", bind=True)
def ingest_task(
    self: Any,
    job_id: str,
    mode: str = "append",
    timezone_override: str | None = None,
    response_time_unit: str | None = None,
) -> dict[str, Any]:
    """Exécute l'ingest pour un job. Retourne un dict de stats.

    `mode` ∈ ``{replace, append, dedup}`` (T-B-34).

    Phase 5.2 étape 3 — ``timezone_override`` / ``response_time_unit`` :
    choix du wizard d'upload, propagés à chaque fichier ingéré (archives
    incluses). ``None`` = réglages serveur.

    Si le fichier est une archive (.zip / .rar), chaque fichier interne est
    ingest separement : le 1er reutilise ``mode``, les suivants passent
    automatiquement en ``append`` pour ne pas s'ecraser entre eux.
    """
    job = jobs.get_job(job_id)
    if job is None:
        log.warning("ingest_task.job_not_found", job_id=job_id)
        return {"status": "skipped", "reason": "job_not_found"}

    if job.session_id is None or job.file_path is None:
        jobs.update_job(
            job_id,
            state="failed",
            error="job missing session_id or file_path",
        )
        return {"status": "failed", "error": "missing_required_fields"}

    file_path = Path(job.file_path)
    if not file_path.exists():
        jobs.update_job(
            job_id,
            state="failed",
            error=f"file vanished before ingest: {file_path.name}",
        )
        return {"status": "failed", "error": "file_missing"}

    jobs.update_job(job_id, state="running", progress_pct=1.0)

    extract_dir: Path | None = None
    try:
        from logs_analyzer.ingester import ingest

        # 1) Archive ? → extraction puis liste de fichiers a ingest
        if is_archive(file_path):
            settings = get_settings()
            extract_dir = Path(
                tempfile.mkdtemp(prefix=f"ingest_{job_id}_", dir=str(file_path.parent))
            )
            try:
                inner_files = extract_archive(
                    file_path,
                    extract_dir,
                    max_total_bytes=settings.max_decompressed_bytes,
                    max_members=settings.max_archive_members,
                    max_extracted_files=settings.max_archive_extracted_files,
                )
            except ArchiveError as exc:
                err = str(exc)[:1000]
                jobs.update_job(job_id, state="failed", error=err)
                metadata.update_session(job.session_id, status="failed", error=err)
                return {"status": "failed", "error": "archive_extract_failed"}
            if not inner_files:
                err = "archive ne contient aucun fichier de logs exploitable"
                jobs.update_job(job_id, state="failed", error=err)
                metadata.update_session(job.session_id, status="failed", error=err)
                return {"status": "failed", "error": "archive_empty"}
            log.info(
                "ingest_task.archive_extracted",
                job_id=job_id,
                archive=file_path.name,
                files=len(inner_files),
            )
            files_to_ingest = inner_files
        else:
            files_to_ingest = [file_path]

        # 2) Ingest sequentiel (1er fichier = mode user, suivants = append)
        total_hits = 0
        gb_hits = 0
        ai_hits = 0
        spoofed_hits = 0
        per_file_errors: list[str] = []
        successful_files = 0

        for idx, current in enumerate(files_to_ingest):
            current_mode = mode if idx == 0 else "append"
            file_label = f"{file_path.name}::{current.name}" if extract_dir else current.name
            try:
                result = _run_coroutine_blocking(
                    ingest(
                        session_id=job.session_id,
                        file_path=current,
                        file_name=file_label,
                        mode=current_mode,
                        job_id=job_id,
                        timezone_override=timezone_override,
                        response_time_unit=response_time_unit,
                    )
                )
                total_hits += result.total_hits
                gb_hits += result.googlebot_hits
                ai_hits += result.ai_bot_hits
                spoofed_hits += result.spoofed_hits
                successful_files += 1
                # Mise a jour de progress entre fichiers (granularite a la file).
                pct = 1.0 + (99.0 * (idx + 1) / max(1, len(files_to_ingest)))
                jobs.update_job(
                    job_id,
                    progress_pct=min(99.0, pct),
                    hits_processed=total_hits,
                )
            except Exception as exc:
                # On capture l'erreur mais on continue sur les autres fichiers
                # de l'archive : un seul fichier corrompu ne doit pas tout
                # invalider.
                msg = f"{current.name}: {exc}"[:300]
                per_file_errors.append(msg)
                log.warning(
                    "ingest_task.file_failed",
                    job_id=job_id,
                    file=current.name,
                    error=str(exc),
                )

        if successful_files == 0:
            err = ("tous les fichiers ont echoue : " + "; ".join(per_file_errors[:5]))[:1000]
            jobs.update_job(job_id, state="failed", error=err)
            metadata.update_session(job.session_id, status="failed", error=err)
            return {"status": "failed", "error": "all_files_failed"}

        # Au moins un fichier a ete ingere → done. Les erreurs partielles
        # restent visibles via le log_manager (ingest_files par fichier).
        #
        # `ingest()` ecrit deja les compteurs cumules (session_hit_stats)
        # apres chaque fichier ; on re-affirme ici l'etat final pour couvrir
        # le cas ou le DERNIER fichier d'une archive a echoue (ingest() a
        # alors marque la session failed alors que des fichiers precedents
        # ont reussi).
        from logs_analyzer.storage import session_hit_stats

        stats = session_hit_stats(job.session_id)
        w_start, w_end = stats["window_start"], stats["window_end"]
        metadata.update_session(
            job.session_id,
            status="processed",
            total_hits=stats["total_hits"],
            googlebot_hits=stats["googlebot_hits"],
            ai_bot_hits=stats["ai_bot_hits"],
            spoofed_hits=stats["spoofed_hits"],
            window_start=w_start.isoformat() if w_start else None,
            window_end=w_end.isoformat() if w_end else None,
        )

        jobs.update_job(
            job_id,
            state="done",
            progress_pct=100.0,
            hits_processed=total_hits,
        )
        try:
            from logs_analyzer.services.analytics_cache import refresh_dashboard_summary

            refresh_dashboard_summary(job.session_id)
        except Exception as exc:
            log.warning(
                "ingest_task.analytics_cache_refresh_failed",
                job_id=job_id,
                session_id=job.session_id,
                error=str(exc),
            )
        try:
            from logs_analyzer.insights import run_engine

            insights = run_engine(job.session_id)
            log.info(
                "ingest_task.insights_refreshed",
                job_id=job_id,
                session_id=job.session_id,
                insights_count=len(insights),
            )
        except Exception as exc:
            log.warning(
                "ingest_task.insights_refresh_failed",
                job_id=job_id,
                session_id=job.session_id,
                error=str(exc),
            )
        # T-B-52 — emet ``ingest.completed`` aux webhooks du projet.
        # Best-effort : un echec d'emission ne doit pas marquer le job
        # failed (le ingest lui-meme a reussi). Le retry par webhook est
        # gere dans la Celery task ``deliver_webhook``.
        try:
            session = metadata.get_session(job.session_id)
            project_id = session.project_id if session is not None else None
            if project_id:
                from logs_analyzer.tasks.webhooks_task import emit_event_async

                emit_event_async(
                    project_id=project_id,
                    event="ingest.completed",
                    payload={
                        "session_id": job.session_id,
                        "job_id": job_id,
                        "total_hits": total_hits,
                        "googlebot_hits": gb_hits,
                        "ai_bot_hits": ai_hits,
                        "files_ingested": successful_files,
                        "files_failed": len(per_file_errors),
                    },
                )
        except Exception as exc:
            log.warning(
                "ingest_task.webhook_emit_failed",
                job_id=job_id,
                session_id=job.session_id,
                error=str(exc),
            )
        return {
            "status": "done",
            "total_hits": total_hits,
            "googlebot_hits": gb_hits,
            "ai_bot_hits": ai_hits,
            "spoofed_hits": spoofed_hits,
            "files_ingested": successful_files,
            "files_failed": len(per_file_errors),
        }
    except Exception as exc:
        log.exception("ingest_task.failed", job_id=job_id, error=str(exc))
        jobs.update_job(
            job_id,
            state="failed",
            error=str(exc)[:1000],
        )
        raise
    finally:
        # Cleanup tempfile et repertoire d'extraction (le worker est
        # responsable, pas le handler HTTP).
        try:
            file_path.unlink(missing_ok=True)
        except OSError as exc:
            log.warning("ingest_task.cleanup_failed", path=str(file_path), error=str(exc))
        if extract_dir is not None:
            cleanup_dir(extract_dir)
