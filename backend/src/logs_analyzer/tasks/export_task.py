"""Celery task for async analytics exports."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import structlog

from logs_analyzer import jobs
from logs_analyzer.api._export import export_file_bytes
from logs_analyzer.services.export_jobs import (
    EXPORT_COLUMNS,
    output_path,
    read_export_spec,
    rows_for_export,
)
from logs_analyzer.tasks.celery_app import celery_app

log = structlog.get_logger()


@celery_app.task(name="logs_analyzer.export", bind=True)
def export_task(self: Any, job_id: str) -> dict[str, Any]:
    """Generate an export file for a queued export job."""
    job = jobs.get_job(job_id)
    if job is None:
        log.warning("export_task.job_not_found", job_id=job_id)
        return {"status": "skipped", "reason": "job_not_found"}
    if job.session_id is None or job.file_path is None:
        jobs.update_job(job_id, state="failed", error="job missing session_id or spec path")
        return {"status": "failed", "error": "missing_required_fields"}

    spec_path = Path(job.file_path)
    if not spec_path.exists():
        jobs.update_job(job_id, state="failed", error="export request spec vanished")
        return {"status": "failed", "error": "spec_missing"}

    jobs.update_job(job_id, state="running", progress_pct=5.0)
    try:
        spec = read_export_spec(spec_path)
        rows = rows_for_export(job.session_id, spec)
        jobs.update_job(job_id, progress_pct=70.0, hits_processed=len(rows))

        data = export_file_bytes(
            rows,
            columns=EXPORT_COLUMNS[spec.resource],
            fmt=spec.fmt,
        )
        target = output_path(job_id, spec)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(target)
        jobs.update_job(
            job_id,
            state="done",
            progress_pct=100.0,
            hits_processed=len(rows),
            file_name=job.file_name,
            file_path=str(target),
        )
        spec_path.unlink(missing_ok=True)
        return {
            "status": "done",
            "rows": len(rows),
            "file_name": job.file_name,
        }
    except Exception as exc:
        log.exception("export_task.failed", job_id=job_id, error=str(exc))
        jobs.update_job(job_id, state="failed", error=str(exc)[:1000])
        raise
