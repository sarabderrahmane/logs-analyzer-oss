"""T-B-16 — Schémas Jobs (Celery)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

JobStateLiteral = Literal["queued", "running", "done", "failed"]
JobKindLiteral = Literal["ingest", "export"]


class IngestJobRead(BaseModel):
    """Snapshot d'un Job — réponse de `GET /jobs/{id}` et SSE."""

    id: str
    session_id: str | None = None
    kind: str = Field(
        ...,
        description="Type de job — pour l'instant `ingest` uniquement",
    )
    state: JobStateLiteral
    progress_pct: float = Field(..., ge=0.0, le=100.0)
    hits_processed: int = Field(..., ge=0)
    error: str | None = None
    file_name: str | None = None
    file_path: str | None = None
    created_at: str
    updated_at: str


class UploadAccepted(BaseModel):
    """Réponse 202 du `POST /sessions/{id}/upload`."""

    job_id: str
    session_id: str
    file_name: str
    size_bytes: int = Field(..., ge=0)
    state: Literal["queued"] = "queued"
    poll_url: str
    stream_url: str


class ExportJobAccepted(BaseModel):
    """RÃ©ponse 202 du `POST /sessions/{id}/exports`."""

    job_id: str
    session_id: str
    resource: str
    format: Literal["csv", "xlsx", "json", "parquet"]
    file_name: str
    state: Literal["queued"] = "queued"
    poll_url: str
    stream_url: str
    download_url: str
