"""T-B-16 — Schémas health/info."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class HealthLiveness(BaseModel):
    """Réponse de `GET /health` — liveness probe."""

    status: Literal["ok"] = "ok"
    version: str


class HealthReadiness(BaseModel):
    """Réponse de `GET /health/ready` — readiness probe."""

    status: Literal["ready", "not_ready"]
    version: str
    checks: dict[str, Any] = Field(
        default_factory=dict,
        description="Détail des sous-systèmes vérifiés (clé → valeur ou message).",
    )
    failures: list[str] | None = Field(
        default=None,
        description="Liste des sous-systèmes en échec (présent ssi status=not_ready).",
    )


class HealthInfo(BaseModel):
    """Réponse de `GET /info`."""

    name: str = "logs-analyzer"
    version: str
    features: dict[str, Any] = Field(
        default_factory=dict,
        description="Feature flags + santé sous-systèmes (auth, ip ranges, ...)",
    )
    limits: dict[str, Any] = Field(
        default_factory=dict,
        description="Limites configurées : max_upload_bytes, rate_limit_*, etc.",
    )
