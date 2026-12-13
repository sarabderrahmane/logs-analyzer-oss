"""Client HTTP pour l'API CrawlObserver (Phase C).

Wraps les routes REST de CrawlObserver utiles à `logs-analyzer` :

- ``GET /api/health``                          → ping
- ``GET /api/sessions``                        → liste paginée des sessions
- ``GET /api/sessions/{id}/stats``             → stats d'une session
- ``GET /api/sessions/{id}/progress``          → état temps réel
- ``GET /api/sessions/{id}/export``            → JSONL gzip stream
- ``POST /api/crawl``                          → déclenche un crawl

Auth : API key (header ``Authorization: Bearer ...``) ou Basic auth, lus
depuis :class:`Settings`. Si ``crawlobserver_base_url`` est vide on
tente de lire ``~/.crawlobserver-api.json`` (fichier de découverte écrit
par CrawlObserver à chaque démarrage).

Tous les méthodes lèvent :class:`CrawlObserverClientError` sur erreur.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import structlog

from logs_analyzer.config import get_settings

log = structlog.get_logger()


DISCOVERY_FILE = ".crawlobserver-api.json"


# ---------------------------------------------------------------------------
# Erreurs
# ---------------------------------------------------------------------------


class CrawlObserverClientError(RuntimeError):
    """Erreur générique du client CrawlObserver."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class CrawlObserverNotConfiguredError(CrawlObserverClientError):
    """Aucun base_url configuré et fichier de découverte introuvable."""


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------


def _discovery_file_path() -> Path:
    """Chemin du fichier ``~/.crawlobserver-api.json`` (cf. server.go)."""
    home = os.path.expanduser("~")
    return Path(home) / DISCOVERY_FILE


def _read_discovery_file() -> dict[str, Any] | None:
    p = _discovery_file_path()
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("crawlobserver.discovery_read_failed", error=str(exc))
        return None


def resolve_base_url() -> str:
    """Retourne l'URL ``http://host:port/api`` cible.

    Priorité : settings.crawlobserver_base_url > fichier de découverte.
    """
    settings = get_settings()
    if settings.crawlobserver_base_url:
        return settings.crawlobserver_base_url.rstrip("/")
    discovery = _read_discovery_file()
    api_url = discovery.get("api_url") if discovery else None
    if isinstance(api_url, str):
        return api_url.rstrip("/")
    raise CrawlObserverNotConfiguredError(
        "CrawlObserver base URL not configured (set CRAWLOBSERVER_BASE_URL "
        f"or run CrawlObserver locally to populate {_discovery_file_path()})."
    )


# ---------------------------------------------------------------------------
# Modèle de session distante (subset utile)
# ---------------------------------------------------------------------------


@dataclass
class RemoteSession:
    id: str
    status: str
    started_at: str | None = None
    finished_at: str | None = None
    pages_crawled: int = 0
    seed_urls: list[str] | None = None
    user_agent: str | None = None
    project_id: str | None = None
    label: str | None = None
    is_running: bool = False
    is_queued: bool = False

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> RemoteSession:
        # CrawlObserver expose les champs en MixedCase (ex: ``ID``, ``StartedAt``).
        return cls(
            id=str(raw.get("ID") or raw.get("id") or ""),
            status=str(raw.get("Status") or raw.get("status") or ""),
            started_at=raw.get("StartedAt") or raw.get("started_at"),
            finished_at=raw.get("FinishedAt") or raw.get("finished_at"),
            pages_crawled=int(raw.get("PagesCrawled") or raw.get("pages_crawled") or 0),
            seed_urls=list(raw.get("SeedURLs") or raw.get("seed_urls") or []),
            user_agent=raw.get("UserAgent") or raw.get("user_agent"),
            project_id=raw.get("ProjectID") or raw.get("project_id"),
            label=raw.get("Label") or raw.get("label"),
            is_running=bool(raw.get("is_running", False)),
            is_queued=bool(raw.get("is_queued", False)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "status": self.status,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "pages_crawled": self.pages_crawled,
            "seed_urls": self.seed_urls or [],
            "user_agent": self.user_agent,
            "project_id": self.project_id,
            "label": self.label,
            "is_running": self.is_running,
            "is_queued": self.is_queued,
        }


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


class CrawlObserverClient:
    """Wrapper minimal autour de :mod:`httpx.AsyncClient`.

    Chaque méthode lève :class:`CrawlObserverClientError` en cas de
    réponse non-2xx ou d'erreur transport, avec un message exploitable
    par l'API/UI.
    """

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        basic_user: str | None = None,
        basic_password: str | None = None,
        timeout: float | None = None,
        export_timeout: float | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        settings = get_settings()
        self._base_url = (base_url or resolve_base_url()).rstrip("/")
        self._api_key = api_key if api_key is not None else settings.crawlobserver_api_key
        self._basic_user = (
            basic_user if basic_user is not None else settings.crawlobserver_basic_user
        )
        self._basic_password = (
            basic_password if basic_password is not None else settings.crawlobserver_basic_password
        )
        self._timeout = timeout if timeout is not None else settings.crawlobserver_timeout_s
        self._export_timeout = (
            export_timeout
            if export_timeout is not None
            else settings.crawlobserver_export_timeout_s
        )
        self._transport = transport

    # -- helpers -----------------------------------------------------------

    @property
    def base_url(self) -> str:
        return self._base_url

    def _auth(self) -> tuple[str, str] | None:
        if self._basic_user and self._basic_password:
            return (self._basic_user, self._basic_password)
        return None

    def _headers(self) -> dict[str, str]:
        h: dict[str, str] = {"Accept": "application/json"}
        if self._api_key:
            h["Authorization"] = f"Bearer {self._api_key}"
        return h

    def _build_client(self, *, timeout: float | None = None) -> httpx.AsyncClient:
        kwargs: dict[str, Any] = {
            "base_url": self._base_url,
            "headers": self._headers(),
            "auth": self._auth(),
            "timeout": timeout or self._timeout,
        }
        if self._transport is not None:
            kwargs["transport"] = self._transport
        return httpx.AsyncClient(**kwargs)

    @staticmethod
    def _raise_for_status(resp: httpx.Response) -> None:
        if resp.is_success:
            return
        try:
            data = resp.json()
            msg = data.get("error") or data.get("message") or resp.text
        except (ValueError, json.JSONDecodeError):
            msg = resp.text
        raise CrawlObserverClientError(
            f"CrawlObserver {resp.request.method} {resp.request.url}: "
            f"{resp.status_code} {msg[:300]}",
            status_code=resp.status_code,
        )

    # -- endpoints ---------------------------------------------------------

    async def health(self) -> dict[str, Any]:
        async with self._build_client() as c:
            try:
                resp = await c.get("/health")
            except httpx.RequestError as exc:
                raise CrawlObserverClientError(
                    f"CrawlObserver unreachable at {self._base_url}: {exc}"
                ) from exc
        self._raise_for_status(resp)
        data: dict[str, Any] = resp.json()
        return data

    async def list_sessions(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        project_id: str | None = None,
        search: str | None = None,
    ) -> tuple[list[RemoteSession], int]:
        params: dict[str, str] = {"limit": str(limit), "offset": str(offset)}
        if project_id:
            params["project_id"] = project_id
        if search:
            params["search"] = search
        async with self._build_client() as c:
            try:
                resp = await c.get("/sessions", params=params)
            except httpx.RequestError as exc:
                raise CrawlObserverClientError(f"CrawlObserver unreachable: {exc}") from exc
        self._raise_for_status(resp)
        body = resp.json()
        # En mode paginated CrawlObserver renvoie {"sessions": [...], "total": N}.
        # En mode legacy : juste la liste.
        if isinstance(body, dict):
            raw_list = body.get("sessions") or []
            total = int(body.get("total") or len(raw_list))
        else:
            raw_list = body
            total = len(raw_list)
        return [RemoteSession.from_api(r) for r in raw_list], total

    async def session_stats(self, session_id: str) -> dict[str, Any]:
        async with self._build_client() as c:
            try:
                resp = await c.get(f"/sessions/{session_id}/stats")
            except httpx.RequestError as exc:
                raise CrawlObserverClientError(f"CrawlObserver unreachable: {exc}") from exc
        self._raise_for_status(resp)
        data: dict[str, Any] = resp.json()
        return data

    async def session_progress(self, session_id: str) -> dict[str, Any]:
        async with self._build_client() as c:
            try:
                resp = await c.get(f"/sessions/{session_id}/progress")
            except httpx.RequestError as exc:
                raise CrawlObserverClientError(f"CrawlObserver unreachable: {exc}") from exc
        self._raise_for_status(resp)
        data: dict[str, Any] = resp.json()
        return data

    async def start_crawl(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not payload.get("seeds"):
            raise CrawlObserverClientError("at least one seed URL is required")
        async with self._build_client() as c:
            try:
                resp = await c.post("/crawl", json=payload)
            except httpx.RequestError as exc:
                raise CrawlObserverClientError(f"CrawlObserver unreachable: {exc}") from exc
        self._raise_for_status(resp)
        data: dict[str, Any] = resp.json()
        return data

    async def download_export(
        self,
        session_id: str,
        target_path: Path,
        *,
        include_html: bool = False,
        chunk_size: int = 1024 * 256,
    ) -> int:
        """Télécharge l'export ``.jsonl.gz`` de la session distante vers ``target_path``.

        Streame les bytes pour ne jamais charger l'export entier en
        mémoire. Retourne la taille écrite en bytes.
        """
        params = {"include_html": "true"} if include_html else {}
        target_path.parent.mkdir(parents=True, exist_ok=True)
        bytes_written = 0
        async with self._build_client(timeout=self._export_timeout) as c:
            try:
                async with c.stream(
                    "GET",
                    f"/sessions/{session_id}/export",
                    params=params,
                ) as resp:
                    if not resp.is_success:
                        # On n'a pas le body en mémoire ; lis le minimum.
                        try:
                            body = (await resp.aread())[:300].decode("utf-8", "replace")
                        except Exception:
                            body = ""
                        raise CrawlObserverClientError(
                            f"download_export failed {resp.status_code}: {body}",
                            status_code=resp.status_code,
                        )
                    with target_path.open("wb") as f:
                        async for chunk in resp.aiter_bytes(chunk_size):
                            if chunk:
                                f.write(chunk)
                                bytes_written += len(chunk)
            except httpx.RequestError as exc:
                raise CrawlObserverClientError(f"CrawlObserver unreachable: {exc}") from exc
        log.info(
            "crawlobserver.download_export",
            session_id=session_id,
            bytes=bytes_written,
            target=str(target_path),
        )
        return bytes_written
