"""Phase 6.2 — schémas des métriques externes par URL."""

from __future__ import annotations

from pydantic import BaseModel, Field


class UrlMetricDefRead(BaseModel):
    """Une métrique importée (catalogue ``url_metric_defs``)."""

    metric: str
    kind: str  # number | text
    urls: int
    min_value: float | None = None
    max_value: float | None = None
    imported_at: str | None = None
    source_file: str | None = None


class UrlMetricsImportResult(BaseModel):
    """Réponse de POST /sessions/{id}/metrics/import."""

    metrics: list[UrlMetricDefRead] = Field(default_factory=list)
    rows_imported: int
    rows_skipped: int
