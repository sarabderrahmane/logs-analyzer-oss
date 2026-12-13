"""T-B-19 / T-B-20 — Middleware request_id.

Génère un UUID v4 par requête, l'expose en :
- contextvar `request_id` (lisible par structlog via merge_contextvars)
- header response `X-Request-Id`

Si le client fournit lui-même un `X-Request-Id` (corrélation amont),
on le respecte tant qu'il a une forme raisonnable (≤ 64 chars,
caractères ASCII lisibles).
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Awaitable, Callable
from contextvars import ContextVar

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

# Contextvar exposé pour les handlers d'erreur et les logs.
request_id_var: ContextVar[str] = ContextVar("request_id", default="")

_INCOMING_RID_RE = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")


def _new_request_id() -> str:
    return str(uuid.uuid4())


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Attache un request_id à chaque requête HTTP."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        incoming = request.headers.get("x-request-id", "")
        rid = incoming if _INCOMING_RID_RE.fullmatch(incoming) else _new_request_id()

        token = request_id_var.set(rid)
        # Bind dans le contextvar structlog pour que tous les logs
        # incluent automatiquement le request_id.
        structlog.contextvars.bind_contextvars(request_id=rid)
        try:
            response = await call_next(request)
        finally:
            structlog.contextvars.unbind_contextvars("request_id")
            request_id_var.reset(token)

        response.headers["X-Request-Id"] = rid
        return response


def current_request_id() -> str | None:
    """Retourne le request_id de la requête en cours, ou None hors contexte."""
    rid = request_id_var.get()
    return rid or None
