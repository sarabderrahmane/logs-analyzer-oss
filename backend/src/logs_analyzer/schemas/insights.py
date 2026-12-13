"""T-B-43 — Schémas pour /sessions/{id}/insights."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

InsightSeverity = Literal["critical", "major", "minor", "info"]
InsightStatus = Literal["todo", "ignored", "resolved"]


class InsightRead(BaseModel):
    """Un insight détecté + persisté."""

    id: str
    insight_key: str
    session_id: str
    pattern: str
    severity: InsightSeverity
    title: str
    summary: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    score: int = 0
    created_at: str
    status: InsightStatus = "todo"
    status_note: str | None = None
    status_updated_at: str | None = None


class InsightsResponse(BaseModel):
    """Réponse de GET /sessions/{id}/insights."""

    items: list[InsightRead] = Field(default_factory=list)
    total: int = 0


class InsightsRunResponse(BaseModel):
    """Réponse de POST /sessions/{id}/insights:run."""

    items: list[InsightRead] = Field(default_factory=list)
    total: int = 0
    patterns_executed: int = 0


class InsightStatusUpdate(BaseModel):
    status: InsightStatus
    note: str | None = Field(default=None, max_length=1000)


class InsightStatusResponse(BaseModel):
    session_id: str
    insight_key: str
    status: InsightStatus
    note: str | None = None
    updated_at: str


class InsightBulkStatusUpdate(BaseModel):
    insight_keys: list[str] = Field(..., min_length=1, max_length=1000)
    status: InsightStatus
    note: str | None = Field(default=None, max_length=1000)


class InsightBulkStatusResponse(BaseModel):
    items: list[InsightStatusResponse] = Field(default_factory=list)
    updated: int = 0
