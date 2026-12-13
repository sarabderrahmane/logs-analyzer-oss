"""Schémas Pydantic pour le module Alerts (Phase F)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AlertRuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    kind: str = Field(...)  # validé en service
    threshold: float
    window_hours: int = Field(default=24, ge=1, le=24 * 30)
    target_session_id: str | None = None
    project_id: str | None = None
    min_sample_size: int = Field(default=0, ge=0)
    webhook_url: str | None = None
    webhook_id: str | None = None
    enabled: bool = True
    cooldown_minutes: int = Field(default=60, ge=0, le=24 * 60)
    # Phase 6.4 étape 3 — périmètre restreint à un segment nommé.
    segment_id: str | None = None


class AlertRulePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    kind: str | None = None
    threshold: float | None = None
    window_hours: int | None = Field(default=None, ge=1, le=24 * 30)
    target_session_id: str | None = None
    project_id: str | None = None
    min_sample_size: int | None = Field(default=None, ge=0)
    webhook_url: str | None = None
    webhook_id: str | None = None
    enabled: bool | None = None
    cooldown_minutes: int | None = Field(default=None, ge=0, le=24 * 60)
    segment_id: str | None = None


class AlertRuleRead(BaseModel):
    id: str
    project_id: str | None = None
    target_session_id: str | None = None
    name: str
    kind: str
    threshold: float
    window_hours: int
    min_sample_size: int
    webhook_url: str | None = None
    webhook_id: str | None = None
    enabled: bool
    cooldown_minutes: int
    last_evaluated_at: str | None = None
    last_value: float | None = None
    last_triggered_at: str | None = None
    # T-B-53 / phase 6.4 — état et workflow d'accusé/résolution.
    last_state: str = "ok"
    acked_at: str | None = None
    acked_by: str | None = None
    resolved_at: str | None = None
    resolved_by: str | None = None
    segment_id: str | None = None
    created_at: str
    updated_at: str


class AlertRulesResponse(BaseModel):
    items: list[AlertRuleRead]


class AlertTriggerRead(BaseModel):
    id: str
    rule_id: str
    fired_at: str
    value: float | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    delivery_status: str | None = None


class AlertEvaluateResponse(BaseModel):
    rule_id: str
    triggered: bool
    value: float | None = None
    sample_size: int = 0
    reason: str
    payload: dict[str, Any] = Field(default_factory=dict)
    delivered: bool = False
    delivery_status: str | None = None
