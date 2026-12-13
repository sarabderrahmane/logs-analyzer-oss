"""Phase 1 — Declenchement automatique d'un crawl CrawlObserver.

Appele depuis l'endpoint d'upload de session pour lancer en parallele
de l'ingest un crawl CrawlObserver sur le ``site_url`` de la session.
Persiste l'``crawlobserver_session_id`` retourne pour permettre au
frontend de poller le progress et d'importer le resultat plus tard.

Echec silencieux : si CrawlObserver est down / mal configure, l'ingest
continue normalement et la session est marquee
``crawlobserver_status='failed'`` pour que l'UI puisse l'indiquer sans
bloquer l'utilisateur.
"""

from __future__ import annotations

from typing import Any

import structlog

from logs_analyzer import metadata
from logs_analyzer.config import get_settings
from logs_analyzer.services.crawlobserver_client import (
    CrawlObserverClient,
    CrawlObserverClientError,
    CrawlObserverNotConfiguredError,
)

log = structlog.get_logger()


def build_crawl_payload(site_url: str) -> dict[str, Any]:
    """Construit le payload ``POST /crawl`` pour un site donne.

    Defaults volontairement modestes (10k pages, depth 5) pour qu'un
    crawl auto ne sature pas la machine. Les utilisateurs qui veulent
    un crawl plus large peuvent le declencher manuellement via
    ``POST /api/crawlobserver/remote/crawl``.

    Le crawl s'identifie comme Googlebot (``crawlobserver_user_agent``) :
    les sites full-JS avec prerender pour robots servent alors le HTML
    rendu — sans ça, aucun lien n'est vu et le maillage est faux.
    """
    return {
        "seeds": [site_url],
        "max_pages": 10_000,
        "max_depth": 5,
        "workers": 4,
        "crawl_scope": "host",
        "fetch_sitemaps": True,
        "store_html": False,
        "user_agent": get_settings().crawlobserver_user_agent,
    }


async def trigger_for_session(session_id: str) -> dict[str, Any] | None:
    """Lance un crawl pour la session et persiste l'id retourne.

    Retourne le dict ``{session_id, status}`` de CrawlObserver, ou
    ``None`` si le declenchement a echoue (logue + persiste status local).
    """
    s = metadata.get_session(session_id)
    if s is None:
        log.warning("auto_crawl.session_not_found", session_id=session_id)
        return None
    if not s.site_url:
        log.info("auto_crawl.skip_no_site_url", session_id=session_id)
        return None

    payload = build_crawl_payload(s.site_url)
    try:
        client = CrawlObserverClient()
    except CrawlObserverNotConfiguredError as exc:
        log.warning(
            "auto_crawl.not_configured",
            session_id=session_id,
            error=str(exc),
        )
        metadata.update_session(session_id, crawlobserver_status="not_configured")
        return None

    try:
        data = await client.start_crawl(payload)
    except CrawlObserverClientError as exc:
        log.warning(
            "auto_crawl.start_failed",
            session_id=session_id,
            error=str(exc),
            status_code=exc.status_code,
        )
        metadata.update_session(session_id, crawlobserver_status="failed")
        return None

    remote_id = str(data.get("session_id") or "")
    if not remote_id:
        log.warning("auto_crawl.no_session_id_returned", session_id=session_id, data=data)
        metadata.update_session(session_id, crawlobserver_status="failed")
        return None

    metadata.update_session(
        session_id,
        crawlobserver_session_id=remote_id,
        crawlobserver_status="triggered",
    )
    log.info(
        "auto_crawl.triggered",
        session_id=session_id,
        site_url=s.site_url,
        remote_session_id=remote_id,
    )
    return data
