"""Dépendances FastAPI partagées par les routeurs.

T-B-09 : `validated_session_id` rejette tout `session_id` qui n'est pas
un UUID v4. Bloque trivialement le path traversal qui pouvait construire
des chemins comme `data/sessions/../../etc/passwd.duckdb` via
``session_db_path()``. La validation se fait via Pydantic/FastAPI sur
le path param, ce qui retourne automatiquement un 422 sans toucher au
filesystem.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException, Path, Request, status

from logs_analyzer import metadata
from logs_analyzer.middleware.auth import request_principal


def validated_session_id(
    request: Request,
    session_id: str = Path(
        ...,
        description="UUID v4 de la session.",
        min_length=36,
        max_length=36,
        pattern=(
            r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}"
            r"-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
        ),
    ),
) -> str:
    """Valide qu'un path param est bien un UUID. Retourne la chaîne canonique."""
    try:
        parsed = uuid.UUID(session_id)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="session_id must be a valid UUID",
        ) from exc
    canonical = str(parsed)
    _ensure_session_access(request, canonical)
    return canonical


def _ensure_session_access(request: Request, session_id: str) -> None:
    """Enforce l'isolation projet pour les cles API DB.

    - auth desactivee / principal absent : compat dev, aucune restriction.
    - cle statique legacy : acces global.
    - JWT Bearer (T-B-50) : acces global ; la granularite role est
      enforcee separement par ``require_role`` sur les routes sensibles.
    - cle projet DB : la session doit appartenir au meme projet.
    - scopes explicites : GET/HEAD demandent session:read, les autres
      methodes demandent session:write (sauf JWT, qui hérite des scopes
      ``{"*"}`` pour admin ou ``{"session:read"}`` pour les autres rôles
      via le middleware).
    """
    principal = request_principal(request)
    if principal is None or principal.get("kind") == "static_api_key":
        return

    session = metadata.get_session(session_id)
    if session is None:
        # Laisser les endpoints existants produire leur 404 specialisee.
        return

    # Isolation projet :
    # - API-keys project-scoped : la session doit appartenir à LEUR projet.
    # - JWT non-admin avec memberships (phase 4.3 étape 1) : la session doit
    #   appartenir à l'un de LEURS projets. Un JWT sans membership garde
    #   l'accès cross-tenant historique (compat MVP single-admin).
    if principal.get("kind") == "project_api_key":
        project_id = principal.get("project_id")
        if not project_id or session.project_id != project_id:
            raise HTTPException(status_code=404, detail=f"session not found: {session_id}")
    elif principal.get("kind") == "jwt":
        member_projects = principal.get("project_ids")
        if member_projects is not None and session.project_id not in member_projects:
            raise HTTPException(status_code=404, detail=f"session not found: {session_id}")

    if request.method == "POST" and request.url.path.endswith(f"/sessions/{session_id}/sql"):
        required = "sql:read"
    else:
        required = (
            "session:read" if request.method in {"GET", "HEAD", "OPTIONS"} else "session:write"
        )
    if not _has_scope(_effective_session_principal(principal, session), required):
        raise HTTPException(status_code=403, detail=f"missing scope: {required}")


def _effective_session_principal(
    principal: dict[str, Any],
    session: Any,
) -> dict[str, Any]:
    """Phase 4.3 étape 2 — rôle par projet pour les JWT membres.

    Le rôle du membership raffine l'accès data SOUS le plafond du rôle
    global : ``scopes effectifs = scopes globaux ∩ scopes du rôle projet``.
    Un editor global déclaré ``viewer`` sur ce projet devient read-only
    ici ; l'inverse (upgrade au-delà du rôle global) est impossible —
    ``require_role`` sur les routes reste le plafond.
    """
    if principal.get("kind") != "jwt":
        return principal
    roles = principal.get("project_roles")
    if not roles or not getattr(session, "project_id", None):
        return principal
    member_role = roles.get(session.project_id)
    if member_role is None:
        # Session hors memberships : le 404 est déjà levé en amont.
        return principal
    from logs_analyzer.middleware.auth import _ROLE_SCOPES

    role_scopes = set(_ROLE_SCOPES.get(member_role, _ROLE_SCOPES["viewer"]))
    raw = principal.get("scopes") or set()
    global_scopes = raw if isinstance(raw, set) else set(raw)
    effective = role_scopes if "*" in global_scopes else (global_scopes & role_scopes)
    return {**principal, "scopes": effective}


def _has_scope(principal: dict[str, Any], required: str) -> bool:
    scopes_raw = principal.get("scopes")
    scopes = scopes_raw if isinstance(scopes_raw, set) else set(scopes_raw or [])
    if "*" in scopes:
        return True
    if required in scopes:
        return True
    # session:* donne acces a session:read + session:write.
    namespace = required.split(":", 1)[0]
    return f"{namespace}:*" in scopes


def principal_has_scope(principal: dict[str, Any] | None, required: str) -> bool:
    """Helper public pour les routes sans session_id dans le path."""
    if principal is None or principal.get("kind") == "static_api_key":
        return True
    return _has_scope(principal, required)
