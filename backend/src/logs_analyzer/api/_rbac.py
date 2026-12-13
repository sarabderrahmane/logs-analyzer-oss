"""T-B-50 / Phase 4.1 — Dépendances RBAC pour les routes FastAPI.

Trois portes déclaratives (audit P1 — centralisation, deny-by-default) :

- :func:`require_role` : la route exige un rôle JWT (ou scopes
  équivalents pour les API keys).
- :func:`require_scope` : la route exige un scope explicite
  (``alert:write``, ``dashboard:write``...) — miroir déclaratif des
  helpers ``principal_has_scope`` historiquement appelés dans les
  handlers. Le *scoping objet/tenant* (la clé projet ne voit que son
  projet) reste dans les handlers car il nécessite l'objet chargé ;
  la porte d'autorisation, elle, est visible sur la route et vérifiée
  par ``tests/integration/test_rbac_matrix.py``.
- :func:`require_global_admin` : réservé aux identités globales
  (clé statique) — utilisé pour la création de projets.

Pattern d'utilisation :

    from logs_analyzer.api._rbac import require_role, require_scope

    @router.delete("/{session_id}", dependencies=[Depends(require_role("admin"))])
    async def delete_session(...):
        ...

    @router.post("/alerts", dependencies=[Depends(require_scope("alert:write"))])
    async def create_alert(...):
        ...

Sémantique :

- ``AUTH_REQUIRED=false`` → pass-through (dev / tests). Le middleware
  laisse déjà tout passer dans ce mode ; on s'aligne.
- ``AUTH_REQUIRED=true`` + JWT Bearer → on vérifie que ``role`` est dans
  la liste autorisée. Sinon 403.
- ``AUTH_REQUIRED=true`` + X-API-Key statique (``Settings.api_keys``) →
  principal a ``scopes = {"*"}``, on traite comme admin-equivalent (les
  intégrations machine ne sont pas role-scoped pour l'instant).
- ``AUTH_REQUIRED=true`` + clé project-scoped → on regarde l'union des
  scopes attachés à la clé. Si elle couvre au moins le set de scopes du
  rôle minimum exigé (cf ``_ROLE_TO_SCOPES``), on accepte. C'est ce qui
  permet à une clé créée avec ``scopes="session:write"`` de POST/PATCH
  les sessions de son projet même quand la route porte
  ``require_role("editor", "admin")``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import HTTPException, Request, status

from logs_analyzer.config import get_settings

# Mapping rôle → scopes équivalents. Tenu en miroir de ``_ROLE_SCOPES`` dans
# ``middleware/auth.py`` (qui fait l'inverse — role → scopes pour JWT). On
# l'utilise ici pour qu'une project API key ``session:write`` soit acceptée
# par ``require_role("editor", ...)`` sans avoir besoin de re-encoder un
# rôle artificiel dans le principal.
_ROLE_TO_SCOPES: dict[str, frozenset[str]] = {
    "admin": frozenset({"*"}),
    "editor": frozenset({"session:write", "sql:read"}),
    "viewer": frozenset({"session:read"}),
}


def require_role(*allowed_roles: str) -> Callable[[Request], dict[str, Any] | None]:
    """Factory : retourne une dépendance FastAPI qui exige que le principal
    soit autorisé par au moins un rôle dans ``allowed_roles``.

    ``allowed_roles`` est typiquement un sous-ensemble de
    ``{"admin", "editor", "viewer"}``. Une route peut combiner plusieurs
    rôles (ex. ``require_role("admin", "editor")`` accepte les deux).

    L'acceptation se fait via deux pistes : (1) JWT avec ``role`` dans
    la liste ; (2) principal porteur de scopes qui contiennent au moins
    un scope équivalent à un rôle autorisé (via ``_ROLE_TO_SCOPES``). La
    seconde piste couvre les clés statiques (``scopes={"*"}`` → admin)
    ET les project API keys provisionnées avec un scope précis.
    """
    if not allowed_roles:
        raise ValueError("require_role needs at least one allowed role")
    allowed = frozenset(allowed_roles)
    # Union des scopes équivalents aux rôles autorisés.
    allowed_scopes: frozenset[str] = frozenset().union(
        *(_ROLE_TO_SCOPES.get(r, frozenset()) for r in allowed)
    )

    def _check(request: Request) -> dict[str, Any] | None:
        # Mode dev / tests : le middleware bypasse, on bypasse aussi pour
        # ne pas casser les fixtures qui tournent sans auth.
        if not get_settings().auth_required:
            return None

        principal = request.scope.get("logs_analyzer.principal")
        if not isinstance(principal, dict):
            # Middleware aurait déjà refusé en 401 — ce cas ne devrait pas
            # arriver, mais on défend.
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="missing principal",
            )

        scopes = principal.get("scopes") or set()
        # ``*`` est admin-equivalent : passe pour n'importe quel allowed.
        if "*" in scopes:
            return principal

        role = principal.get("role")
        if isinstance(role, str) and role in allowed:
            return principal

        # Project API key (pas de rôle) : on accepte si la clé porte au
        # moins un scope équivalent à un rôle autorisé.
        if scopes & allowed_scopes:
            return principal

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"role {role!r} not in {sorted(allowed)}",
        )

    return _check


def _principal_scopes(principal: dict[str, Any]) -> set[str]:
    raw = principal.get("scopes")
    return raw if isinstance(raw, set) else set(raw or [])


def _has_scope(principal: dict[str, Any], required: str) -> bool:
    """Sémantique identique à ``api._dependencies._has_scope`` :
    ``*`` passe tout, match exact, ou wildcard de namespace (``alert:*``)."""
    scopes = _principal_scopes(principal)
    if "*" in scopes or required in scopes:
        return True
    namespace = required.split(":", 1)[0]
    return f"{namespace}:*" in scopes


def require_scope(*required_scopes: str) -> Callable[[Request], dict[str, Any] | None]:
    """Factory : dépendance qui exige AU MOINS UN des scopes requis.

    Réplique la sémantique des helpers in-handler historiques
    (``principal_has_scope``) pour ne pas changer de comportement :
    - ``AUTH_REQUIRED=false`` → pass-through (dev / tests) ;
    - principal absent (ne peut arriver qu'auth off) ou clé statique
      legacy (``scopes={"*"}`` implicite) → pass ;
    - JWT / clé projet : au moins un scope requis doit matcher, sinon 403.
    """
    if not required_scopes:
        raise ValueError("require_scope needs at least one scope")
    required = tuple(required_scopes)

    def _check(request: Request) -> dict[str, Any] | None:
        if not get_settings().auth_required:
            return None
        principal = request.scope.get("logs_analyzer.principal")
        if not isinstance(principal, dict) or principal.get("kind") == "static_api_key":
            return principal if isinstance(principal, dict) else None
        if any(_has_scope(principal, s) for s in required):
            return principal
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"missing scope: {required[0]}",
        )

    return _check


def require_global_admin(request: Request) -> dict[str, Any] | None:
    """Dépendance : identités globales uniquement (clé statique legacy).

    Les clés projet ET les JWT sont refusés — sémantique historique de
    ``projects._ensure_global_admin`` (la création de projet est une
    opération d'infrastructure, pas une action utilisateur)."""
    if not get_settings().auth_required:
        return None
    principal = request.scope.get("logs_analyzer.principal")
    if not isinstance(principal, dict) or principal.get("kind") == "static_api_key":
        return principal if isinstance(principal, dict) else None
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="global admin key required",
    )
