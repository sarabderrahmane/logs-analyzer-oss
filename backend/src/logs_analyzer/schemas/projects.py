"""T-B-49 — Schémas projects, users, api keys."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

UserRole = Literal["viewer", "editor", "admin"]


class ProjectRead(BaseModel):
    """Snapshot d'un projet (réponse canonique de ``GET /projects/{ref}``)."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": "00000000-0000-0000-0000-000000000002",
                "slug": "default",
                "name": "Default project",
                "owner_id": "00000000-0000-0000-0000-000000000001",
                "created_at": "2026-04-30T10:00:00Z",
                "updated_at": "2026-04-30T10:00:00Z",
            }
        }
    )

    id: str
    slug: str
    name: str
    owner_id: str | None = None
    created_at: str
    updated_at: str


class ProjectCreate(BaseModel):
    model_config = {"extra": "forbid"}

    name: str = Field(..., min_length=1, max_length=200)
    slug: str | None = Field(default=None, min_length=1, max_length=64, pattern=r"^[a-z0-9-]+$")


class ProjectPatch(BaseModel):
    model_config = {"extra": "forbid"}

    name: str | None = Field(default=None, min_length=1, max_length=200)
    slug: str | None = Field(default=None, min_length=1, max_length=64, pattern=r"^[a-z0-9-]+$")


class ProjectDeleted(BaseModel):
    status: Literal["deleted"] = "deleted"
    project_id: str


# ---------------------------------------------------------------------------
# API keys
# ---------------------------------------------------------------------------


class ApiKeyRead(BaseModel):
    id: str
    hashed_key_prefix: str
    project_id: str
    scopes: str = ""
    expires_at: str | None = None
    created_at: str


class ApiKeyCreated(ApiKeyRead):
    raw_key: str = Field(
        ...,
        description=(
            "Clé brute (à conserver, non rejouable). Affichée une seule fois à la création."
        ),
    )


class ApiKeyCreate(BaseModel):
    model_config = {"extra": "forbid"}

    scopes: str = Field(default="", max_length=200)
    expires_at: str | None = Field(default=None, description="ISO 8601")


class ApiKeyDeleted(BaseModel):
    status: Literal["deleted"] = "deleted"
    api_key_id: str


# ---------------------------------------------------------------------------
# Phase 4.3 étape 1 — memberships par projet
# ---------------------------------------------------------------------------

MembershipRole = Literal["viewer", "editor"]


class MembershipRead(BaseModel):
    """Un lien user JWT (email) ↔ projet."""

    id: str
    user_email: str
    project_id: str
    role: MembershipRole
    created_at: str


class MembershipCreate(BaseModel):
    model_config = {"extra": "forbid"}

    email: str = Field(..., min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    role: MembershipRole = "viewer"


class MembershipDeleted(BaseModel):
    status: Literal["deleted"] = "deleted"
    user_email: str
    project_id: str


# ---------------------------------------------------------------------------
# Users (auth Phase 4 minimal)
# ---------------------------------------------------------------------------


class UserRead(BaseModel):
    id: str
    email: str
    role: UserRole
    created_at: str
    updated_at: str


class UserCreate(BaseModel):
    model_config = {"extra": "forbid"}

    email: str = Field(..., min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(..., min_length=8, max_length=128)
    role: UserRole = "viewer"


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str | None = None
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 — OAuth2 RFC 6750 vocabulary
    expires_in: int


class RefreshRequest(BaseModel):
    refresh_token: str
