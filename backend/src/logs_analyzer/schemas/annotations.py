"""T-B-44 — Schémas annotations."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

AnnotationKind = Literal["release", "migration", "incident", "note"]


class AnnotationCreate(BaseModel):
    """POST body."""

    kind: AnnotationKind
    ts: str = Field(..., description="ISO 8601 timestamp.")
    label: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


class AnnotationPatch(BaseModel):
    """PATCH body."""

    kind: AnnotationKind | None = None
    ts: str | None = None
    label: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


class AnnotationRead(BaseModel):
    """Une annotation persistée."""

    id: str
    session_id: str
    kind: AnnotationKind
    ts: str
    label: str
    description: str | None = None
    created_at: str
    updated_at: str
