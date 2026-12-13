"""T-B-21 — Middleware Prometheus.

Incrémente `http_requests_total` et observe `http_request_duration_seconds`
sur chaque requête. Pour éviter l'explosion de cardinalité (un label
`path` par UUID), on utilise la **route template** FastAPI plutôt que le
path concret. Exemple : `/api/v1/sessions/{session_id}/stats` au lieu de
`/api/v1/sessions/abc-123-.../stats`.

Si la route n'est pas connue (404), on retombe sur `unmatched`.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from logs_analyzer.observability.metrics import (
    http_request_duration_seconds,
    http_requests_total,
)


def _route_template(request: Request) -> str:
    """Retourne le template Starlette/FastAPI pour la requête."""
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    if isinstance(path, str) and path:
        return path
    return "unmatched"


class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        start = time.perf_counter()
        try:
            response = await call_next(request)
            status = response.status_code
        except Exception:
            duration = time.perf_counter() - start
            tpl = _route_template(request)
            http_requests_total.labels(method=request.method, path=tpl, status="500").inc()
            http_request_duration_seconds.labels(method=request.method, path=tpl).observe(duration)
            raise

        duration = time.perf_counter() - start
        tpl = _route_template(request)
        http_requests_total.labels(method=request.method, path=tpl, status=str(status)).inc()
        http_request_duration_seconds.labels(method=request.method, path=tpl).observe(duration)
        return response
