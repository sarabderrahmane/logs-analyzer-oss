"""T-B-50 — Cleanup périodique des refresh tokens expirés.

La table ``auth_refresh_tokens`` grossit à chaque login/rotation (1 row par
JTI émis). Le JWT lui-même est rejeté côté ``decode_token`` via le claim
``exp``, donc garder des rows expirés ne crée pas de vulnérabilité — mais
pour la propreté on les purge une fois par jour via Celery beat.

Eager mode (tests / dev sans Redis) : exécution sync, comportement
identique au mode prod.
"""

from __future__ import annotations

from typing import Any

import structlog

from logs_analyzer.tasks.celery_app import celery_app

log = structlog.get_logger()


@celery_app.task(name="logs_analyzer.auth.purge_refresh_tokens", bind=True)
def purge_refresh_tokens(self: Any) -> dict[str, int]:
    """Supprime les rows ``auth_refresh_tokens`` dont ``expires_at`` est
    dans le passé. Retourne le nombre de rows supprimés."""
    from logs_analyzer.services.auth_service import purge_expired_refresh_tokens

    removed = purge_expired_refresh_tokens()
    log.info("auth.purge_refresh_tokens_done", removed=removed)
    return {"removed": removed}
