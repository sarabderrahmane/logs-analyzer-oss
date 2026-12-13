"""Schémas Pydantic pour les endpoints CrawlObserver (Phase A/B).

Voir ``api/crawlobserver.py`` pour leur usage.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CrawlImportResponse(BaseModel):
    """Résultat d'un POST /sessions/{id}/crawlobserver/import."""

    model_config = ConfigDict(extra="ignore")

    import_id: str
    pages: int = 0
    links: int = 0
    robots: int = 0
    sitemaps: int = 0
    sitemap_urls: int = 0
    unknown_records: int = 0
    invalid_records: int = 0
    duration_ms: int = 0
    external_session_id: str | None = None
    warnings: list[str] = Field(default_factory=list)


class CrawlImportRow(BaseModel):
    id: str
    external_source: str
    external_session_id: str | None = None
    label: str | None = None
    imported_at: datetime
    pages_count: int = 0
    links_count: int = 0
    robots_count: int = 0
    sitemaps_count: int = 0
    sitemap_urls_count: int = 0
    warnings_count: int = 0
    duration_ms: int | None = None


class CrawlEnrichResult(BaseModel):
    pages_used: int


class CoverageResponse(BaseModel):
    in_logs_only: int = 0
    in_crawl_only: int = 0
    in_both: int = 0
    in_sitemap: int = 0
    in_sitemap_and_crawl: int = 0
    in_sitemap_and_logs: int = 0
    in_all_three: int = 0
    total_distinct_urls: int = 0


class DepthBucket(BaseModel):
    depth: int | None = None
    urls: int = 0
    hits: int = 0
    avg_hits_per_url: float | None = None


class PagerankBucket(BaseModel):
    bucket: int
    pagerank_min: float | None = None
    pagerank_max: float | None = None
    urls: int = 0
    hits: int = 0
    avg_hits_per_url: float | None = None


class IndexabilityWasteRow(BaseModel):
    url: str
    crawl_status: int | None = None
    index_reason: str | None = None
    canonical_is_self: bool | None = None
    hits: int = 0


class CanonicalWasteRow(BaseModel):
    url: str
    canonical: str | None = None
    hits: int = 0


class StatusWasteRow(BaseModel):
    crawl_status: int | None = None
    urls: int = 0
    hits: int = 0


class CrawlOrphanRow(BaseModel):
    url: str
    depth: int | None = None
    pagerank: float | None = None
    is_indexable: bool | None = None


class LogOrphanRow(BaseModel):
    url_path: str | None = None
    url_query: str | None = None
    hits: int = 0
    last_hit: datetime | None = None


class TemplateRatioRow(BaseModel):
    template: str | None = None
    crawl_urls: int = 0
    hits: int = 0


# ---------------------------------------------------------------------------
# Phase C — client API CrawlObserver
# ---------------------------------------------------------------------------


class RemoteHealth(BaseModel):
    base_url: str
    reachable: bool
    detail: str | None = None


class RemoteSessionRow(BaseModel):
    id: str
    status: str
    started_at: str | None = None
    finished_at: str | None = None
    pages_crawled: int = 0
    seed_urls: list[str] = Field(default_factory=list)
    user_agent: str | None = None
    project_id: str | None = None
    label: str | None = None
    is_running: bool = False
    is_queued: bool = False


class RemoteSessionsResponse(BaseModel):
    items: list[RemoteSessionRow]
    total: int


class RemoteImportRequest(BaseModel):
    """Body de POST /sessions/{id}/crawlobserver/import-from-remote."""

    remote_session_id: str
    label: str | None = None
    include_html: bool = False
    replace_existing: bool = True
    enrich_logs: bool = True


class RemoteCrawlRequest(BaseModel):
    """Body de POST /crawlobserver/remote/crawl (déclenche un crawl distant)."""

    seeds: list[str] = Field(..., min_length=1)
    max_pages: int | None = None
    max_depth: int | None = None
    workers: int | None = None
    delay: str | None = None
    store_html: bool = False
    crawl_scope: str | None = None
    project_id: str | None = None
    user_agent: str | None = None
    crawl_sitemap_only: bool = False
    fetch_sitemaps: bool | None = None
    ignore_robots: bool = False
    exclude_patterns: list[str] | None = None


class RemoteCrawlResponse(BaseModel):
    session_id: str
    status: str
