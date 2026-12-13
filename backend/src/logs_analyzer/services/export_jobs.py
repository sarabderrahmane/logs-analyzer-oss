"""Async export jobs for heavy analytics downloads."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

from logs_analyzer import aggregator, jobs
from logs_analyzer.api._export import EXPORT_EXTENSIONS, ExportFormat
from logs_analyzer.config import export_jobs_dir, get_settings

ExportResource = Literal["top-urls", "by-template", "orphans", "stale", "sample-hits"]

EXPORT_COLUMNS: dict[ExportResource, list[str]] = {
    "top-urls": ["url_path", "hits", "days_crawled", "last_seen", "template", "indexable"],
    "by-template": ["template", "urls", "hits", "avg_ttfb_ms"],
    "orphans": ["url_path", "hits", "first_seen", "last_seen"],
    "stale": ["url_path", "template", "total_hits", "last_seen", "days_since"],
    "sample-hits": [
        "ts",
        "method",
        "url_path",
        "url_query",
        "status",
        "response_time_ms",
        "bytes_sent",
        "client_ip",
        "user_agent",
        "bot_family",
        "bot_subtype",
        "bot_verified",
        "bot_spoofed",
        "bot_verification",
        "bot_verification_reason",
        "bot_verification_source",
    ],
}


@dataclass(frozen=True)
class ExportJobSpec:
    resource: ExportResource
    fmt: ExportFormat
    bot_family: str | None = "googlebot"
    filters_clause: str = ""
    filters_params: list[Any] | None = None
    sort_field: str = "hits"
    sort_dir: str = "desc"
    min_hits: int = 1
    min_days: int = 30
    limit: int | None = None
    status_min: int | None = None
    status_max: int | None = None
    url_glob: str | None = None


def export_filename(resource: ExportResource, fmt: ExportFormat) -> str:
    return f"{resource}.{EXPORT_EXTENSIONS[fmt]}"


def enqueue_export_job(session_id: str, spec: ExportJobSpec) -> jobs.Job:
    """Create a queued export job and persist its request spec."""
    job = jobs.create_job(
        session_id=session_id,
        kind="export",
        file_name=export_filename(spec.resource, spec.fmt),
        file_path=None,
    )
    spec_path = export_jobs_dir() / f"{job.id}.request.json"
    spec_path.write_text(json.dumps(asdict(spec), ensure_ascii=False), encoding="utf-8")
    jobs.update_job(job.id, file_path=str(spec_path))
    refreshed = jobs.get_job(job.id)
    return refreshed or job


def read_export_spec(path: Path) -> ExportJobSpec:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return ExportJobSpec(
        resource=raw["resource"],
        fmt=raw["fmt"],
        bot_family=raw.get("bot_family"),
        filters_clause=raw.get("filters_clause") or "",
        filters_params=raw.get("filters_params") or [],
        sort_field=raw.get("sort_field") or "hits",
        sort_dir=raw.get("sort_dir") or "desc",
        min_hits=int(raw.get("min_hits") or 1),
        min_days=int(raw.get("min_days") or 30),
        limit=raw.get("limit"),
        status_min=raw.get("status_min"),
        status_max=raw.get("status_max"),
        url_glob=raw.get("url_glob"),
    )


def output_path(job_id: str, spec: ExportJobSpec) -> Path:
    return export_jobs_dir() / f"{job_id}.{EXPORT_EXTENSIONS[spec.fmt]}"


def rows_for_export(session_id: str, spec: ExportJobSpec) -> list[dict[str, Any]]:
    """Materialize rows for a supported export resource."""
    filters_params = spec.filters_params or []
    max_rows = get_settings().max_export_rows
    limit = min(int(spec.limit or max_rows), max_rows)
    bot_family = spec.bot_family or "googlebot"

    if spec.resource == "top-urls":
        return aggregator.top_crawled_urls(
            session_id,
            bot_family=bot_family,
            limit=limit,
            offset=0,
            sort_field=spec.sort_field,
            sort_dir=spec.sort_dir,
            url_filters_clause=spec.filters_clause,
            url_filters_params=filters_params,
        )
    if spec.resource == "by-template":
        return aggregator.hits_by_template(
            session_id,
            bot_family=bot_family,
            url_filters_clause=spec.filters_clause,
            url_filters_params=filters_params,
        )[:limit]
    if spec.resource == "orphans":
        return aggregator.orphan_pages(
            session_id,
            bot_family=bot_family,
            min_hits=spec.min_hits,
            url_filters_clause=spec.filters_clause,
            url_filters_params=filters_params,
        )[:limit]
    if spec.resource == "stale":
        return aggregator.stale_pages(
            session_id,
            bot_family=bot_family,
            min_days_silent=spec.min_days,
            url_filters_clause=spec.filters_clause,
            url_filters_params=filters_params,
        )[:limit]
    if spec.resource == "sample-hits":
        return aggregator.sample_hits(
            session_id,
            bot_family=spec.bot_family,
            status_min=spec.status_min,
            status_max=spec.status_max,
            url_glob=spec.url_glob,
            url_filters_clause=spec.filters_clause,
            url_filters_params=filters_params,
            limit=limit,
        )
    raise ValueError(f"unsupported export resource: {spec.resource}")
