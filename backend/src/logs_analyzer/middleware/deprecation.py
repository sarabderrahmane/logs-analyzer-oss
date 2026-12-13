"""T-B-17 — Middleware Sunset / Deprecation pour les chemins `/api/*` legacy.

Tout chemin commençant par `/api/` mais PAS par `/api/v1/` est considéré
comme l'alias legacy (rétrocompat) qui sera retiré en Phase 4. On
ajoute :
  - `Deprecation: true`
  - `Sunset: <date>` (HTTP-date format RFC 9745, ex. Wed, 01 Apr 2027 00:00:00 GMT)
  - `Link: </api/v1{path}>; rel="successor-version"`

Les endpoints publics non préfixés (`/health`, `/info`, `/metrics`) ne
sont pas affectés.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

# Date HTTP fixe à laquelle le mirror /api/* sera retiré (Phase 4).
SUNSET_DATE = "Thu, 01 Apr 2027 00:00:00 GMT"


class DeprecationMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        path = request.url.path
        if path.startswith("/api/") and not path.startswith("/api/v1/"):
            response.headers["Deprecation"] = "true"
            response.headers["Sunset"] = SUNSET_DATE
            successor = "/api/v1" + path[len("/api") :]
            response.headers["Link"] = f'<{successor}>; rel="successor-version"'
        return response
