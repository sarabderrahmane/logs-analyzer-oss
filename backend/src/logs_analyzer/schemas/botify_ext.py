"""Phase 3 — Schémas pour endpoints Botify-grade (EXT + T-B-47/48)."""

from __future__ import annotations

from pydantic import BaseModel, Field


# EXT-1 — desindexation risk
class DesindexRiskRow(BaseModel):
    url_path: str
    last_seen: str
    total_hits: int = 0
    days_silent: int = 0


# EXT-2 — cache 304
class CacheByFamilyRow(BaseModel):
    family: str
    hits_304: int
    pct_of_family: float


class CacheTimelinePoint(BaseModel):
    day: str
    hits_304: int


class CacheHitsResponse(BaseModel):
    by_family: list[CacheByFamilyRow] = Field(default_factory=list)
    timeline: list[CacheTimelinePoint] = Field(default_factory=list)


# EXT-3 — active pages
class ActivePageRow(BaseModel):
    url_path: str
    seo_hits: int | None = None
    bot_hits: int | None = None
    last_seen: str | None = None


# EXT-6 — depth x frequency
class DepthFrequencyRow(BaseModel):
    depth: int
    urls: int
    hits: int
    avg_hits_per_url: float


class DepthFrequencyResponse(BaseModel):
    rows: list[DepthFrequencyRow] = Field(default_factory=list)
    three_clicks_warning: bool = False


# T-B-47 — heatmap
class HeatmapCell(BaseModel):
    dow: int = Field(..., ge=0, le=6, description="0=lundi..6=dimanche")
    hour: int = Field(..., ge=0, le=23)
    hits: int


# T-B-46 — diff
class DiffRow(BaseModel):
    url_path: str
    value_a: float
    value_b: float
    delta_abs: float
    delta_pct: float | None = None


class DiffResponse(BaseModel):
    rows: list[DiffRow] = Field(default_factory=list)
    dimension: str
    template: str | None = None
    period_a: dict[str, str]
    period_b: dict[str, str]


# T-B-48 — url-param-patterns
class UrlParamPatternRow(BaseModel):
    fingerprint: str
    occurrences: int
    sample_keys: list[str] = Field(default_factory=list)
    looks_like_session: bool = False
