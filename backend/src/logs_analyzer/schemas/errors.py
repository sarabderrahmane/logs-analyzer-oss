"""T-B-16 / T-B-19 — Schéma `ErrorResponse` normalisé.

Forme stable retournée par les handlers globaux pour TOUS les statuts
≥ 400 :

  {
    "code": "session_not_found",
    "message": "session not found",
    "detail": {"session_id": "abc..."},
    "request_id": "uuid-...",
    "timestamp": "2026-04-30T..."
  }

Les `code` sont des identifiants stables (snake_case) que le frontend
peut switcher pour rendre une UI ciblée. Les `message` sont localisés
en français (langue UI primaire de logs-analyzer).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ErrorCode = Literal[
    "validation_error",
    "session_not_found",
    "session_not_processed",
    "session_archived",
    "job_not_found",
    "rate_limited",
    "unauthorized",
    "forbidden",
    "not_found",
    "method_not_allowed",
    "payload_too_large",
    "unsupported_media_type",
    "internal_error",
    "service_unavailable",
]


class ErrorResponse(BaseModel):
    """Réponse standard d'erreur (≥ 400)."""

    code: ErrorCode = Field(
        ...,
        description="Identifiant stable de l'erreur — switchable côté client.",
    )
    message: str = Field(..., description="Message court FR pour l'utilisateur.")
    detail: dict[str, Any] | None = Field(
        default=None,
        description="Contexte supplémentaire (champs invalides, IDs, etc.).",
    )
    request_id: str | None = Field(
        default=None,
        description="ID de requête (UUID v4) — disponible dans `X-Request-Id` aussi.",
    )
    timestamp: str = Field(
        ...,
        description="ISO 8601 UTC du moment où l'erreur a été produite.",
    )
