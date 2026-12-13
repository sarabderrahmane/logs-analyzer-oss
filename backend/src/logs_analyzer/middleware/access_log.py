"""T-B-20 — Middleware access log.

Loggue chaque requête HTTP en :
  {event: 'http_request', method, path, status, duration_ms,
   request_id, client_host}

Le `request_id` est déjà bind dans le contextvar structlog par
`RequestIdMiddleware`, donc structlog l'ajoute automatiquement.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from logs_analyzer.config import get_settings

logger = structlog.get_logger("logs_analyzer.access")


class AccessLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        start = time.perf_counter()
        try:
            response = await call_next(request)
            status_code = response.status_code
        except Exception:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.exception(
                "http_request_failed",
                method=request.method,
                path=request.url.path,
                duration_ms=duration_ms,
                client_host=request.client.host if request.client else None,
            )
            raise

        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Process-Time-Ms"] = str(duration_ms)
        response.headers["Server-Timing"] = f"app;dur={duration_ms}"

        log_method = logger.info
        slow_request_log_ms = get_settings().slow_request_log_ms
        if slow_request_log_ms and duration_ms >= slow_request_log_ms:
            log_method = logger.warning
        log_method(
            "http_request",
            method=request.method,
            path=request.url.path,
            status=status_code,
            duration_ms=duration_ms,
            client_host=request.client.host if request.client else None,
        )
        return response
