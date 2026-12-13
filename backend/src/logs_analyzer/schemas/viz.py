"""Phase 5 — Schémas pour endpoints de visualisations Botify-grade.

Tous les endpoints listés dans F5B-1..F5B-8. Modèles plats, sérialisent
ce que les aggregators retournent.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# F5B-1 — crawl-by-bot-timeline
# ---------------------------------------------------------------------------


class BotTimelinePoint(BaseModel):
    day: str
    hits: int


class BotFamilySeries(BaseModel):
    family: str
    color_hint: str | None = None
    points: list[BotTimelinePoint] = Field(default_factory=list)


class CrawlByBotTimeline(BaseModel):
    bot_families: list[BotFamilySeries] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# F5B-2 — discovery-funnel
# ---------------------------------------------------------------------------


class FunnelStage(BaseModel):
    name: str
    count: int = 0
    dropoff_pct_from_previous: float | None = None


class DiscoveryFunnel(BaseModel):
    stages: list[FunnelStage] = Field(default_factory=list)
    sitemap_present: bool = False
    enrich_done: bool = False


# ---------------------------------------------------------------------------
# F5B-3 — crawl-ratio-by-template
# ---------------------------------------------------------------------------


class CrawlRatioByTemplateRow(BaseModel):
    template: str
    total_urls_known: int = 0
    urls_crawled: int = 0
    ratio_crawled: float = 0.0
    hits_googlebot: int = 0


class CrawlRatioByTemplateResponse(BaseModel):
    rows: list[CrawlRatioByTemplateRow] = Field(default_factory=list)
    enrich_done: bool = False


# ---------------------------------------------------------------------------
# F5B-4 — days-since-crawl-histogram
# ---------------------------------------------------------------------------


class DaysSinceCrawlBucket(BaseModel):
    label: str
    count: int = 0
    danger: bool = False


class DaysSinceCrawlHistogram(BaseModel):
    buckets: list[DaysSinceCrawlBucket] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# F5B-5 — mobile-desktop-by-template
# ---------------------------------------------------------------------------


class MobileDesktopRow(BaseModel):
    template: str
    mobile_hits: int = 0
    desktop_hits: int = 0
    total: int = 0
    mobile_pct: float = 0.0
    desktop_pct: float = 0.0
    warning: bool = False


class MobileDesktopByTemplate(BaseModel):
    templates: list[MobileDesktopRow] = Field(default_factory=list)
    enrich_done: bool = False


# ---------------------------------------------------------------------------
# F5B-6 — bot-by-template-heatmap
# ---------------------------------------------------------------------------


class HeatmapRow(BaseModel):
    bot_family: str


class HeatmapCol(BaseModel):
    template: str


class HeatmapBotTemplateCell(BaseModel):
    row_idx: int
    col_idx: int
    hits: int


class BotByTemplateHeatmap(BaseModel):
    rows: list[HeatmapRow] = Field(default_factory=list)
    cols: list[HeatmapCol] = Field(default_factory=list)
    cells: list[HeatmapBotTemplateCell] = Field(default_factory=list)
    enrich_done: bool = False


# ---------------------------------------------------------------------------
# F5B-7 — status-code-matrix
# ---------------------------------------------------------------------------


class StatusCodeMatrixCell(BaseModel):
    day: str
    code: str
    count: int


class StatusCodeMatrix(BaseModel):
    days: list[str] = Field(default_factory=list)
    codes: list[str] = Field(default_factory=list)
    cells: list[StatusCodeMatrixCell] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# F5B-8 — health-scores
# ---------------------------------------------------------------------------


class PageHealthRow(BaseModel):
    url_path: str
    score: int = 0
    reasons: list[str] = Field(default_factory=list)
    template: str | None = None
    last_seen: str | None = None


class PageHealthScores(BaseModel):
    """Note : si la table sitemap_urls n'est pas peuplée, le critere
    `in_sitemap` (20 pts) est attribué automatiquement (don't penalize)."""

    items: list[PageHealthRow] = Field(default_factory=list)
    total: int = 0
    sitemap_present: bool = False
