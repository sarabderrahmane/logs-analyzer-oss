"""Schémas Pydantic pour les dashboards serveur (Phase G)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DashboardCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    layout: dict[str, Any] = Field(default_factory=dict)
    project_id: str | None = None
    session_id: str | None = None
    slug: str | None = Field(default=None, max_length=100)


class DashboardPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    layout: dict[str, Any] | None = None
    project_id: str | None = None
    session_id: str | None = None
    slug: str | None = Field(default=None, max_length=100)


class DashboardRead(BaseModel):
    id: str
    project_id: str | None = None
    session_id: str | None = None
    name: str
    slug: str | None = None
    layout: dict[str, Any] = Field(default_factory=dict)
    share_token: str | None = None
    created_by: str | None = None
    created_at: str
    updated_at: str


class DashboardPublicRead(BaseModel):
    """Variante publique : pas de share_token exposé, pas de created_by."""

    id: str
    name: str
    slug: str | None = None
    layout: dict[str, Any] = Field(default_factory=dict)
    project_id: str | None = None
    session_id: str | None = None
    created_at: str
    updated_at: str


class DashboardsResponse(BaseModel):
    items: list[DashboardRead]


class DashboardShareResponse(BaseModel):
    id: str
    share_token: str | None
    share_url: str | None
