"""T-B-16 — Schémas Sessions."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SessionStatus = Literal["created", "processing", "processed", "failed"]


class SessionRead(BaseModel):
    """Snapshot d'une session — réponse canonique de `GET /sessions/{id}`."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": "11111111-2222-3333-4444-555555555555",
                "label": "shop.example.com — avril 2026",
                "site_url": "https://shop.example.com",
                "status": "processed",
                "created_at": "2026-04-15T10:00:00Z",
                "updated_at": "2026-04-15T10:30:00Z",
                "file_name": "logs.gz",
                "window_start": "2026-04-01T00:00:00",
                "window_end": "2026-04-15T00:00:00",
                "total_hits": 21930,
                "googlebot_hits": 5580,
                "ai_bot_hits": 320,
                "spoofed_hits": 0,
                "error": None,
            }
        }
    )

    id: str = Field(..., description="UUID v4 de la session")
    label: str = Field(..., description="Libellé éditorial choisi par l'utilisateur")
    site_url: str = Field(..., description="URL du site analysé")
    status: SessionStatus
    created_at: str = Field(..., description="ISO 8601 UTC")
    updated_at: str
    file_name: str | None = None
    window_start: str | None = None
    window_end: str | None = None
    total_hits: int | None = None
    googlebot_hits: int | None = None
    ai_bot_hits: int | None = None
    spoofed_hits: int | None = None
    error: str | None = None
    project_id: str | None = None
    uploaded_bytes: int = 0
    # Phase 1 — auto-crawl CrawlObserver
    crawlobserver_session_id: str | None = Field(
        default=None,
        description="ID de la session CrawlObserver liee (auto-declenchee a l'upload).",
    )
    crawlobserver_status: str | None = Field(
        default=None,
        description="State local du crawl auto : triggered | failed | not_configured | None.",
    )
    # Phase 2 / 3 — Google integrations
    gsc_property: str | None = Field(
        default=None,
        description="Propriete Search Console (ex: 'sc-domain:example.com').",
    )
    ga4_property_id: str | None = Field(
        default=None,
        description="GA4 propertyId numerique (ex: '395120145').",
    )


class SessionCreate(BaseModel):
    """Payload `POST /sessions` — création d'une session vide."""

    label: str = Field(..., min_length=1, max_length=200)
    site_url: str = Field(..., min_length=1, max_length=500)


class SessionPatch(BaseModel):
    """T-B-23 — payload `PATCH /sessions/{id}`.

    Tous les champs optionnels. Seuls ceux fournis sont mis à jour ;
    les autres sont préservés (PATCH partiel, pas PUT).

    Champs ajoutés ultérieurement (notes, default_timezone) demanderont
    une migration SQLite — réservés pour Phase 2.
    """

    model_config = {"extra": "forbid"}

    label: str | None = Field(default=None, min_length=1, max_length=200)
    site_url: str | None = Field(default=None, min_length=1, max_length=500)


class SessionDeleted(BaseModel):
    """Réponse de `DELETE /sessions/{id}`."""

    status: Literal["deleted"] = "deleted"
    session_id: str


class EnrichRequest(BaseModel):
    """Payload `POST /sessions/{id}/enrich`.

    Les pages sont volontairement non typées (Any) parce que le format
    dépend du crawler utilisé en amont. La couche `enrich_with_pages`
    fait son propre validation au niveau du `storage`.
    """

    pages: list[dict[str, Any]] = Field(
        ...,
        description=(
            "Liste de dicts avec url_path, url_query (optionnel), "
            "page_template, page_indexable, page_canonical_self, page_depth"
        ),
    )


class EnrichResult(BaseModel):
    """Réponse de `POST /sessions/{id}/enrich`."""

    enriched: int = Field(..., description="Nombre de hits enrichis avec succès")
