"""Phase 3 — Schémas pour les endpoints `/sessions/{id}/ai-bots/*` et GEO."""

from __future__ import annotations

from pydantic import BaseModel, Field


class AiTopTemplate(BaseModel):
    """Une ligne de top templates par bot IA."""

    template: str
    hits: int


class AiFamilyCoverage(BaseModel):
    """T-B-39 — couverture d'une famille IA."""

    family: str
    hits: int
    url_count: int
    ratio_vs_googlebot: float | None = Field(
        default=None,
        description="Pct hits famille / hits Googlebot. None si Googlebot=0.",
    )
    last_hit: str | None = None
    top_templates: list[AiTopTemplate] = Field(default_factory=list)


class AiCoverageResponse(BaseModel):
    """Réponse de `GET /sessions/{id}/ai-bots/coverage`."""

    families: list[AiFamilyCoverage] = Field(default_factory=list)
    googlebot_hits: int = 0
    total_ai_hits: int = 0


# ---------------------------------------------------------------------------
# T-B-40 — compliance robots.txt
# ---------------------------------------------------------------------------


class AiComplianceRow(BaseModel):
    """Ligne par famille pour `GET /sessions/{id}/ai-bots/compliance`."""

    family: str
    total_hits: int
    violations: int = Field(
        ..., description="Nombre de hits sur des URLs marquées Disallow pour ce bot."
    )
    sample_violation_urls: list[str] = Field(default_factory=list)


class AiComplianceResponse(BaseModel):
    """Réponse de `GET /sessions/{id}/ai-bots/compliance`."""

    robots_url: str | None = Field(
        default=None,
        description="URL d'où le robots.txt a été chargé (None si pas fourni).",
    )
    rows: list[AiComplianceRow] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# T-B-41 — timeline pivot
# ---------------------------------------------------------------------------


class AiTimelinePoint(BaseModel):
    """Une ligne du pivot ai-bots/timeline.

    Modèle ouvert : un point a forcément ``bucket_ts`` + N champs de comptage
    (un par famille IA présente). Pydantic accepte les champs additionnels
    via ``model_config["extra"] = "allow"``.
    """

    bucket_ts: str

    model_config = {"extra": "allow"}


# ---------------------------------------------------------------------------
# T-B-42 — spoof radar
# ---------------------------------------------------------------------------


class SpoofSuspect(BaseModel):
    """Un (IP, family) suspect."""

    client_ip: str
    family: str
    hits: int
    score: int = Field(..., description="Score 0-100, plus haut = plus suspect.")
    reasons: list[str] = Field(default_factory=list)
    inconclusive_hits: int = Field(
        default=0,
        description=(
            "Phase 3.1 — hits de cette IP dont l'authenticité est restée "
            "indéterminée (timeout DNS, IP privée, ranges non chargées). "
            "À afficher comme incertitude, pas comme spoof avéré."
        ),
    )


class SpoofRadarResponse(BaseModel):
    """Réponse de `GET /sessions/{id}/ai-bots/spoof-radar`."""

    suspects: list[SpoofSuspect] = Field(default_factory=list)
    total_suspect_hits: int = 0


# ---------------------------------------------------------------------------
# EXT-5 — score GEO/AEO
# ---------------------------------------------------------------------------


class GeoTopUrl(BaseModel):
    url_path: str
    hits: int


class GeoScoreResponse(BaseModel):
    """Réponse de `GET /sessions/{id}/geo-score`."""

    score: int = Field(..., ge=0, le=100)
    breakdown: dict[str, int] = Field(default_factory=dict)
    googlebot_baseline: int = 0
    top_urls_geo: list[GeoTopUrl] = Field(default_factory=list)
