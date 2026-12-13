"""T-B-26 — Helpers de doc OpenAPI.

- `responses_404_422` : réponses standards à brancher sur tous les
  endpoints qui peuvent retourner 404/422 (la majorité), pour que
  Swagger affiche le schéma `ErrorResponse` au lieu d'un schéma
  générique.
- `responses_409` : pour les endpoints analytics qui exigent
  `session.status == processed`.
- `set_security_scheme` : injecte le schéma `APIKeyHeader` sur l'app
  pour que Swagger UI affiche le bouton « Authorize ».
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI

from logs_analyzer.schemas.errors import ErrorResponse

_ERROR_SCHEMA = {"model": ErrorResponse}

responses_404: dict[int | str, dict[str, Any]] = {
    404: {**_ERROR_SCHEMA, "description": "Ressource introuvable"},
}
responses_422: dict[int | str, dict[str, Any]] = {
    422: {**_ERROR_SCHEMA, "description": "Erreur de validation des paramètres"},
}
responses_409: dict[int | str, dict[str, Any]] = {
    409: {
        **_ERROR_SCHEMA,
        "description": (
            "État incompatible — typiquement la session n'est pas encore "
            "`processed` (upload requis avant analytics)."
        ),
    },
}
responses_404_422: dict[int | str, dict[str, Any]] = {
    **responses_404,
    **responses_422,
}
responses_404_409_422: dict[int | str, dict[str, Any]] = {
    **responses_404,
    **responses_409,
    **responses_422,
}


def set_security_scheme(app: FastAPI) -> None:
    """T-B-26 — déclare le schéma APIKeyHeader dans openapi.json.

    On l'attache après la première génération du spec pour ne pas
    forcer toute route à exiger l'auth (c'est conditionnel via
    `AUTH_REQUIRED`).
    """
    original = app.openapi

    def custom_openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        spec = original()
        components = spec.setdefault("components", {})
        security_schemes = components.setdefault("securitySchemes", {})
        security_schemes.setdefault(
            "APIKeyHeader",
            {
                "type": "apiKey",
                "in": "header",
                "name": "X-API-Key",
                "description": (
                    "Clé API listée dans Settings.api_keys. Requise "
                    "uniquement si `AUTH_REQUIRED=true`."
                ),
            },
        )
        app.openapi_schema = spec
        return spec

    app.openapi = custom_openapi  # type: ignore[method-assign]
