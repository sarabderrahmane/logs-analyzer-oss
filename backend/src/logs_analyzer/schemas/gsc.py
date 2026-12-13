"""Schémas Pydantic pour le module GSC (Phase E)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class GscImportResponse(BaseModel):
    import_id: str
    kind: str
    rows: int = 0
    duration_ms: int = 0
    invalid_rows: int = 0
    file_name: str | None = None
    warnings: list[str] = Field(default_factory=list)


class GscImportRow(BaseModel):
    id: str
    source: str
    kind: str
    label: str | None = None
    file_name: str | None = None
    imported_at: str
    row_count: int = 0
    duration_ms: int | None = None


class GscOverlap(BaseModel):
    gsc_total: int = 0
    logs_total: int = 0
    crawl_total: int = 0
    gsc_only: int = 0
    gsc_and_logs: int = 0
    gsc_and_crawl: int = 0
    gsc_in_all: int = 0


class GscNoCrawlRow(BaseModel):
    page_url: str
    clicks: int = 0
    impressions: int = 0
    position: float | None = None


class GscNoClicksRow(BaseModel):
    url: str
    hits: int = 0
    clicks: int = 0
    impressions: int = 0


class GscHighPrLowImpressionsRow(BaseModel):
    url: str
    pagerank: float | None = None
    impressions: int = 0
    clicks: int = 0


class GscQueryRow(BaseModel):
    query: str
    clicks: int = 0
    impressions: int = 0
    position: float | None = None
    ctr: float | None = None


class GscSeoImpactSummary(BaseModel):
    """T-B-51 — KPI consolide "logs x GSC".

    ``wasted_crawl_ratio`` est ``None`` quand la session n'a aucune URL
    crawlee par ``bot_family`` (evite un 100% trompeur sur une DB vide).
    """

    bot_urls: int = 0
    bot_hits: int = 0
    urls_with_clicks: int = 0
    wasted_crawl_urls: int = 0
    wasted_crawl_ratio: float | None = None
    total_clicks: int = 0
    total_impressions: int = 0
