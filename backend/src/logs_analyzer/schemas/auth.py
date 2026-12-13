"""T-B-50 — Schémas Pydantic pour les endpoints ``/auth/*``."""

from __future__ import annotations

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    """Body de ``POST /api/v1/auth/login``.

    On garde un ``str`` plutôt qu'un ``EmailStr`` pour ne pas tirer
    ``email-validator`` comme dépendance : le seul email configurable est
    celui de l'admin, déjà validé à la main par l'opérateur."""

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1)


class RefreshRequest(BaseModel):
    """Body de ``POST /api/v1/auth/refresh``."""

    refresh_token: str = Field(min_length=1)


class TokenPair(BaseModel):
    """Réponse standard d'un login / refresh — schéma compatible OAuth 2.0
    bearer (``token_type="bearer"`` fixé)."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"  # noqa: S105 — OAuth 2 bearer scheme name, not a secret
    role: str


class AccessTokenOnly(BaseModel):
    """Réponse de ``POST /auth/refresh`` — on ne renvoie qu'un nouvel access
    token. Le refresh reste valide jusqu'à expiration."""

    access_token: str
    token_type: str = "bearer"  # noqa: S105 — OAuth 2 bearer scheme name, not a secret
    role: str


class MeResponse(BaseModel):
    """Réponse de ``GET /api/v1/auth/me`` — identité du porteur du token."""

    email: str
    role: str


# ---------------------------------------------------------------------------
# User management (T-B-50 multi-users — admin-only)
# ---------------------------------------------------------------------------


class UserOut(BaseModel):
    """Représentation publique d'un user. ``password_argon2`` n'apparaît
    JAMAIS dans la réponse — c'est une donnée write-only au POST."""

    id: str
    email: str
    role: str
    enabled: bool
    created_at: str
    updated_at: str


class CreateUserRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=1024)
    role: str = Field(default="viewer")


class UpdatePasswordRequest(BaseModel):
    password: str = Field(min_length=8, max_length=1024)


class SetEnabledRequest(BaseModel):
    enabled: bool


class UpdateRoleRequest(BaseModel):
    """Body de ``PATCH /auth/users/{id}/role`` (admin-only).

    Le service valide que ``role`` est dans ``ALLOWED_ROLES``
    (``admin``/``editor``/``viewer``)."""

    role: str = Field(min_length=1, max_length=32)


class RevokeSessionsResponse(BaseModel):
    """Réponse de ``POST /auth/users/{id}/revoke-sessions``."""

    revoked: int
