"""Schémas Pydantic pour le Log Manager (Phase D)."""

from __future__ import annotations

from pydantic import BaseModel


class IngestFileRow(BaseModel):
    id: str
    job_id: str | None = None
    file_name: str
    file_path: str | None = None
    size_bytes: int | None = None
    ingested_at: str
    duration_ms: int | None = None
    status: str
    error: str | None = None
    detected_format: str | None = None
    timezone_assumed: str | None = None
    total_lines: int = 0
    parsed_hits: int = 0
    rejected_lines: int = 0
    error_rate: float = 0.0
    window_start: str | None = None
    window_end: str | None = None
    bot_hits: int = 0
    seo_visit_hits: int = 0
    mode: str | None = None


class IngestFilesResponse(BaseModel):
    items: list[IngestFileRow]
    total: int
    aggregate_total_lines: int = 0
    aggregate_parsed_hits: int = 0
    aggregate_rejected_lines: int = 0
    aggregate_error_rate: float = 0.0


class ParseErrorRow(BaseModel):
    ingest_file_id: str
    line_number: int
    raw_line: str | None = None
    reason: str | None = None
    recorded_at: str | None = None


class ReprocessResult(BaseModel):
    job_id: str
    status: str = "queued"
    file_name: str
