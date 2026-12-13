"""T-B-52 — Schémas webhooks."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

WebhookKind = Literal["slack", "teams", "http"]
WebhookEvent = Literal["ingest.completed", "insight.created", "alert.fired"]


class WebhookRead(BaseModel):
    id: str
    project_id: str
    kind: WebhookKind
    url: str
    events: str
    enabled: bool
    last_delivered_at: str | None = None
    last_status_code: int | None = None
    last_error: str | None = None
    created_at: str
    updated_at: str


class WebhookCreate(BaseModel):
    model_config = {"extra": "forbid"}

    kind: WebhookKind = "http"
    url: str = Field(..., min_length=8, max_length=2048)
    secret: str | None = Field(default=None, min_length=8, max_length=128)
    events: list[WebhookEvent] = Field(default_factory=list)


class WebhookDeleted(BaseModel):
    status: Literal["deleted"] = "deleted"
    webhook_id: str


class WebhookTrigger(BaseModel):
    """Body de POST /webhooks/{id}/trigger pour test."""

    model_config = {"extra": "forbid"}

    event: WebhookEvent
    payload: dict[str, Any] = Field(default_factory=dict)


class WebhookTriggered(BaseModel):
    webhook_id: str
    status_code: int | None
    error: str | None
