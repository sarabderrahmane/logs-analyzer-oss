"""T-B-19 — Handlers globaux + helpers pour produire des `ErrorResponse`.

Tous les handlers retournent une `JSONResponse` matchant `ErrorResponse`.

Codes mappés :
- ValidationError → 422 / `validation_error`
- HTTPException 404 (avec detail "session not found") → 404 / `session_not_found`
- HTTPException 404 (avec detail "job not found")     → 404 / `job_not_found`
- HTTPException 409 (avec detail status="…")          → 409 / `session_not_processed`
- HTTPException 401 → 401 / `unauthorized`
- HTTPException 403 → 403 / `forbidden`
- HTTPException 429 → 429 / `rate_limited`
- HTTPException 413 → 413 / `payload_too_large`
- HTTPException 415 → 415 / `unsupported_media_type`
- HTTPException 405 → 405 / `method_not_allowed`
- HTTPException autre → matched par status code
- Exception non gérée → 500 / `internal_error` (loggué avec request_id)
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import structlog
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import Request

from logs_analyzer.middleware.request_id import current_request_id
from logs_analyzer.schemas.errors import ErrorCode, ErrorResponse

logger = structlog.get_logger(__name__)


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def make_error_response(
    *,
    status_code: int,
    code: ErrorCode,
    message: str,
    detail: dict[str, Any] | None = None,
) -> JSONResponse:
    """Construit une `JSONResponse` ErrorResponse stable."""
    body = ErrorResponse(
        code=code,
        message=message,
        detail=detail,
        request_id=current_request_id(),
        timestamp=_now_iso(),
    )
    return JSONResponse(body.model_dump(), status_code=status_code)


# Mapping HTTP status → (ErrorCode, message FR par défaut)
_STATUS_TO_CODE: dict[int, tuple[ErrorCode, str]] = {
    400: ("validation_error", "Requete invalide"),
    401: ("unauthorized", "Authentification requise"),
    403: ("forbidden", "Acces refuse"),
    404: ("not_found", "Ressource introuvable"),
    405: ("method_not_allowed", "Methode HTTP non autorisee"),
    409: ("session_not_processed", "Etat incompatible avec l'operation demandee"),
    413: ("payload_too_large", "Charge trop volumineuse"),
    415: ("unsupported_media_type", "Type de media non supporte"),
    422: ("validation_error", "Donnees invalides"),
    429: ("rate_limited", "Trop de requetes, reessayez plus tard"),
    500: ("internal_error", "Erreur interne du service"),
    503: ("service_unavailable", "Service temporairement indisponible"),
}


def _detail_to_dict(detail: Any) -> dict[str, Any] | None:
    """Normalise le `detail` d'une HTTPException en dict (ou None)."""
    if detail is None:
        return None
    if isinstance(detail, dict):
        return detail
    if isinstance(detail, str):
        return {"message": detail}
    if isinstance(detail, list):
        return {"errors": detail}
    return {"value": str(detail)}


def _refine_code(status_code: int, detail: Any) -> tuple[ErrorCode, str]:
    """Affine le code/message si le detail HTTPException permet de
    distinguer (ex. session_not_found vs job_not_found vs not_found).
    """
    base_code, base_msg = _STATUS_TO_CODE.get(
        status_code, ("internal_error", "Erreur interne du service")
    )
    if status_code == 404 and isinstance(detail, str):
        if "session not found" in detail.lower():
            return "session_not_found", "Session introuvable"
        if "job not found" in detail.lower():
            return "job_not_found", "Job introuvable"
    if status_code == 409 and isinstance(detail, str):
        return "session_not_processed", detail
    if status_code == 422 and isinstance(detail, str):
        return "validation_error", detail
    return base_code, base_msg


async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    """Handler unifié pour HTTPException (FastAPI + Starlette)."""
    code, default_msg = _refine_code(exc.status_code, exc.detail)
    detail = _detail_to_dict(exc.detail)
    # Si le detail est juste un message string, on le hisse en `message`.
    message = default_msg
    if isinstance(detail, dict) and "message" in detail and isinstance(detail["message"], str):
        message = detail["message"]
        detail = {k: v for k, v in detail.items() if k != "message"} or None
    return make_error_response(
        status_code=exc.status_code,
        code=code,
        message=message,
        detail=detail,
    )


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """422 — erreur de validation Pydantic / FastAPI.

    On normalise les erreurs : ``ctx`` peut contenir une instance
    d'exception (ex. ``ValueError`` levée par un ``field_validator``)
    qui n'est pas JSON-serializable. On stringifie ces objets.
    """

    def _safe(d: Any) -> Any:
        if isinstance(d, dict):
            return {k: _safe(v) for k, v in d.items()}
        if isinstance(d, list | tuple):
            return [_safe(v) for v in d]
        if isinstance(d, str | int | float | bool) or d is None:
            return d
        return str(d)

    return make_error_response(
        status_code=422,
        code="validation_error",
        message="Donnees invalides",
        detail={"errors": _safe(exc.errors())},
    )


async def unhandled_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    """500 — exception non capturée. Loggue + retourne ErrorResponse."""
    logger.exception(
        "unhandled_exception",
        path=str(request.url.path),
        method=request.method,
        exc_type=type(exc).__name__,
    )
    return make_error_response(
        status_code=500,
        code="internal_error",
        message="Erreur interne du service",
        detail={"type": type(exc).__name__},
    )


def install_error_handlers(app: FastAPI) -> None:
    """Branche les 3 handlers globaux sur l'app."""
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(
        RequestValidationError,
        validation_exception_handler,  # type: ignore[arg-type]
    )
    app.add_exception_handler(Exception, unhandled_exception_handler)
