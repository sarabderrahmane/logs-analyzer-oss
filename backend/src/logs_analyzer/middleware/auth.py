"""T-B-11 + T-B-50 — Authentification API key + JWT bearer.

Trois sources d'identité acceptées, dans l'ordre :

1. ``Authorization: Bearer <jwt>`` (T-B-50 access token).
2. ``X-API-Key: <static>`` validé contre ``Settings.api_keys``
   (clés globales statiques, héritage T-B-11).
3. ``X-API-Key: <project-key>`` validé contre la table ``api_keys``
   (clés project-scoped, T-B-49).

Si ``auth_required=False`` (dev), tout passe sans aucune vérification.
``/auth/*`` et les paths publics (``/health``, ``/docs``, etc.) sont
toujours accessibles — ``/auth/login`` doit forcément être joignable
sans token.
"""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from logs_analyzer.config import get_settings

PUBLIC_PATHS: frozenset[str] = frozenset(
    {
        "/health",
        "/health/ready",
        "/info",
        "/metrics",  # T-B-21 — Prometheus scraper public
        "/docs",
        "/openapi.json",
        "/redoc",
    }
)

# Endpoints d'auth — toujours joignables (sinon impossible de se logger ni
# de se déconnecter proprement). ``/auth/logout`` ne demande explicitement
# pas de Bearer : on veut qu'un user dont l'access est expiré (cas typique
# "Logout après long away") puisse quand même révoquer son refresh côté
# serveur. Sans cette entrée, ``AUTH_REQUIRED=true`` faisait taper 401 par
# le middleware avant que le handler ne tourne — la révocation n'arrivait
# jamais, et le frontend (fire-and-forget keepalive) ne voyait rien.
_AUTH_PUBLIC_SUFFIXES: tuple[str, ...] = (
    "/auth/login",
    "/auth/refresh",
    "/auth/logout",
)


def _is_public(path: str) -> bool:
    if path in PUBLIC_PATHS:
        return True
    if path.startswith("/docs") or path.startswith("/redoc"):
        return True
    return any(path.endswith(suf) for suf in _AUTH_PUBLIC_SUFFIXES)


class ApiKeyMiddleware:
    """ASGI middleware Starlette/FastAPI compatible."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def _run_as(
        self,
        principal: dict[str, Any] | None,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        """Exécute l'app avec l'acteur d'audit dérivé du principal.

        Phase 4.2 (audit P1) — pose ``audit.current_actor`` pour la durée
        de la requête : tous les ``audit.record()`` des handlers héritent
        de l'identité authentifiée sans la passer explicitement.
        """
        from logs_analyzer.audit import actor_from_principal, current_actor

        token = current_actor.set(actor_from_principal(principal))
        try:
            await self.app(scope, receive, send)
        finally:
            current_actor.reset(token)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        settings = get_settings()
        if not settings.auth_required:
            await self.app(scope, receive, send)
            return

        path: str = scope.get("path", "")
        if _is_public(path):
            await self.app(scope, receive, send)
            return

        headers: dict[bytes, bytes] = dict(scope.get("headers") or [])

        # 1) Bearer JWT (T-B-50). On essaie d'abord car c'est le mode "moderne" ;
        # un Bearer invalide tombe simplement sur les fallback API-key.
        bearer = _extract_bearer(headers)
        if bearer is not None:
            principal = _principal_from_bearer(bearer)
            if principal is not None:
                scope["logs_analyzer.principal"] = principal
                await self._run_as(principal, scope, receive, send)
                return
            # Bearer présent mais invalide → on refuse plutôt que de fallback
            # sur l'API key, sinon un client mal configuré pourrait croire
            # qu'il s'authentifie côté JWT alors qu'il passe en API key.
            await _send_error(send, 401, "invalid bearer token")
            return

        # 2) X-API-Key (legacy + project-scoped).
        key = (headers.get(b"x-api-key") or b"").decode("latin-1", errors="replace").strip()

        if not key:
            await _send_error(send, 401, "missing credentials (Bearer or X-API-Key)")
            return

        # Comparaison constant-time pour éviter le timing attack
        for valid in settings.api_keys:
            if secrets.compare_digest(key, valid):
                principal = {
                    "kind": "static_api_key",
                    "project_id": None,
                    "scopes": {"*"},
                    "api_key_id": None,
                }
                scope["logs_analyzer.principal"] = principal
                await self._run_as(principal, scope, receive, send)
                return

        try:
            from logs_analyzer.services.tenancy import verify_api_key

            rec = verify_api_key(key)
        except Exception:
            rec = None
        if rec is not None:
            principal = {
                "kind": "project_api_key",
                "project_id": rec.project_id,
                "scopes": _parse_scopes(rec.scopes),
                "api_key_id": rec.id,
            }
            scope["logs_analyzer.principal"] = principal
            await self._run_as(principal, scope, receive, send)
            return

        await _send_error(send, 403, "invalid API key")


def _extract_bearer(headers: dict[bytes, bytes]) -> str | None:
    """Extrait la valeur d'un ``Authorization: Bearer ...`` (insensible à la
    casse du schéma). Retourne ``None`` si absent ou mal formé."""
    raw = headers.get(b"authorization")
    if not raw:
        return None
    value = raw.decode("latin-1", errors="replace").strip()
    if len(value) < 8 or value[:7].lower() != "bearer ":
        return None
    token = value[7:].strip()
    return token or None


_ROLE_SCOPES: dict[str, frozenset[str]] = {
    # ``*`` matche tout ce que ``_has_scope`` peut tester ; équivalent
    # super-user. Réservé à ``admin`` parce que les routes admin-only
    # passent par ``require_role("admin")``, qui n'inspecte pas les scopes.
    "admin": frozenset({"*"}),
    # ``editor`` peut écrire les sessions (upload, delete contenu, ré-ingest),
    # et lancer des reads SQL côté ``sql:read``. Il ne peut PAS gérer les
    # users (``require_role("admin")`` reste le garde-fou côté ``/auth/users``)
    # ni supprimer une session entière (``DELETE /sessions/{id}`` est aussi
    # admin-only — cf. ``api/sessions.py``).
    "editor": frozenset({"session:read", "session:write", "sql:read"}),
    # ``viewer`` = read-only.
    "viewer": frozenset({"session:read"}),
}


def _principal_from_bearer(token: str) -> dict[str, Any] | None:
    """Vérifie un access JWT et retourne le principal correspondant.
    Retourne ``None`` si invalide / expiré / pas un access token — le caller
    décide alors quoi faire (refuser plutôt que fallback)."""
    from logs_analyzer.services.auth_service import AuthError, decode_token

    try:
        claims = decode_token(token, expected_kind="access")
    except AuthError:
        return None
    # Mapping rôle → scopes. Un rôle inconnu (forge ou downgrade non couvert)
    # tombe sur l'ensemble le plus restrictif plutôt que sur "rien" — sinon
    # un token avec ``role`` exotique passerait le middleware mais échouerait
    # de manière confuse sur chaque route. ``viewer`` reste l'option safe.
    scopes: set[str] = set(_ROLE_SCOPES.get(claims.role, _ROLE_SCOPES["viewer"]))

    # Phase 4.3 — isolation projet des JWT non-admin :
    # - ``project_roles`` dict {project_id: role} si le user a ≥1 membership
    #   (étape 2 : le rôle par projet raffine l'accès data SOUS le plafond
    #   du rôle global) ; ``None`` = non restreint.
    # - ``TENANCY_STRICT=true`` : sans membership, l'accès devient VIDE
    #   ({}) au lieu du cross-tenant historique — deny-by-default.
    project_roles: dict[str, str] | None = None
    if claims.role != "admin":
        try:
            from logs_analyzer.services.tenancy import project_roles_for_email

            project_roles = project_roles_for_email(claims.sub)
        except Exception:  # pragma: no cover — metadata DB indisponible
            # Fail-open vers le comportement historique plutôt que de
            # bloquer toute l'API sur un souci SQLite.
            project_roles = None
        if project_roles is None and get_settings().tenancy_strict:
            project_roles = {}
    return {
        "kind": "jwt",
        "project_id": None,
        "project_roles": project_roles,
        "project_ids": list(project_roles) if project_roles is not None else None,
        "scopes": scopes,
        "subject": claims.sub,
        "role": claims.role,
    }


async def _send_error(send: Send, status_code: int, message: str) -> None:
    response = JSONResponse({"detail": message}, status_code=status_code)
    await response(
        scope={"type": "http"},
        receive=_noop_receive,
        send=send,
    )


async def _noop_receive() -> Message:
    return {"type": "http.request"}


# Fonction helper pour Request.client.host robuste
def client_ip(request: Request) -> str:
    # X-Forwarded-For prioritaire derrière proxy (Cloudflare, nginx)
    xff = request.headers.get("x-forwarded-for", "")
    if xff:
        return xff.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"


def _parse_scopes(raw: str | None) -> set[str]:
    """Normalise scopes CSV/space-separated."""
    if raw is None or not raw.strip():
        return {"*"}
    return {part.strip() for chunk in raw.split(",") for part in chunk.split() if part.strip()}


def request_principal(request: Request) -> dict[str, Any] | None:
    """Retourne le principal pose par le middleware auth, si disponible."""
    principal = request.scope.get("logs_analyzer.principal")
    return principal if isinstance(principal, dict) else None
