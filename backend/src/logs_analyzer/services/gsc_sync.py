"""Phase 2 — Sync GSC via Service Account (alternative au CSV upload).

Pull les donnees Pages + Queries de Search Console via l'API
``searchanalytics.query`` pour la periode demandee, puis insere dans les
memes tables que :mod:`gsc_import` (``gsc_imports``, ``gsc_pages``,
``gsc_queries``) avec ``source='api'`` pour la tracabilite.

Le SA doit etre autorise sur la propriete cote Search Console (Settings >
Users) — sinon l'API retourne 403, qu'on relaye en
``GoogleNotAuthorizedError``.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any
from urllib.parse import urlsplit

import structlog

from logs_analyzer.services.google_credentials import (
    SCOPE_GSC,
    GoogleNotAuthorizedError,
    get_credentials,
)
from logs_analyzer.storage import (
    bulk_insert_via_copy,
    init_db,
    session_db_connection,
    url_full_hash,
)

log = structlog.get_logger()


PAGE_BATCH = 2000
QUERY_BATCH = 2000

# Limite max de rows pull par dimension. GSC retourne 25k max par requete ;
# on pagine jusqu'a 100k pour ne pas saturer DuckDB.
MAX_ROWS_PER_DIMENSION = 100_000


@dataclass
class GscSyncResult:
    pages_import_id: str | None = None
    queries_import_id: str | None = None
    pages_rows: int = 0
    queries_rows: int = 0
    duration_ms: int = 0
    warnings: list[str] = field(default_factory=list)
    date_from: str = ""
    date_to: str = ""
    property: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "pages_import_id": self.pages_import_id,
            "queries_import_id": self.queries_import_id,
            "pages_rows": self.pages_rows,
            "queries_rows": self.queries_rows,
            "duration_ms": self.duration_ms,
            "warnings": self.warnings[:50],
            "date_from": self.date_from,
            "date_to": self.date_to,
            "property": self.property,
        }


def _split_url(page: str) -> tuple[str, str]:
    """Coupe ``https://x.com/p?q=1`` en (path, query) — meme logique que
    :mod:`gsc_import` pour cohabiter dans les memes tables."""
    if not page:
        return ("/", "")
    parts = urlsplit(page)
    path = parts.path or "/"
    return (path, parts.query or "")


def _build_service() -> Any:
    """Construit un client Search Console v1. Erreur claire si non
    configure / non installe."""
    from googleapiclient.discovery import build

    creds = get_credentials(SCOPE_GSC)
    return build("searchconsole", "v1", credentials=creds, cache_discovery=False)


def list_properties() -> list[dict[str, Any]]:
    """Liste les proprietes GSC accessibles au Service Account.

    Retourne une liste de ``{siteUrl, permissionLevel}``. Vide si le SA
    n'a aucune permission (l'utilisateur doit l'ajouter via GSC UI).
    """
    svc = _build_service()
    sites = svc.sites().list().execute()
    return [
        {
            "siteUrl": str(s.get("siteUrl") or ""),
            "permissionLevel": str(s.get("permissionLevel") or ""),
        }
        for s in (sites.get("siteEntry") or [])
    ]


def _query_paginated(
    svc: Any,
    *,
    site_url: str,
    dimensions: list[str],
    date_from: str,
    date_to: str,
    row_limit: int = 25_000,
) -> list[dict[str, Any]]:
    """Pagine ``searchanalytics.query`` jusqu'a epuisement.

    Limite globale ``MAX_ROWS_PER_DIMENSION`` pour eviter qu'un site avec
    millions d'URLs ne sature DuckDB / la session.
    """
    rows: list[dict[str, Any]] = []
    start_row = 0
    while True:
        body = {
            "startDate": date_from,
            "endDate": date_to,
            "dimensions": dimensions,
            "rowLimit": row_limit,
            "startRow": start_row,
            "type": "web",
        }
        resp = svc.searchanalytics().query(siteUrl=site_url, body=body).execute()
        chunk = resp.get("rows") or []
        rows.extend(chunk)
        if len(chunk) < row_limit:
            break
        start_row += row_limit
        if start_row >= MAX_ROWS_PER_DIMENSION:
            log.warning(
                "gsc_sync.row_cap_hit",
                site_url=site_url,
                dimensions=dimensions,
                cap=MAX_ROWS_PER_DIMENSION,
            )
            break
    return rows


def sync_property(
    *,
    log_session_id: str,
    site_url: str,
    date_from: str | None = None,
    date_to: str | None = None,
) -> GscSyncResult:
    """Pull pages + queries pour une session, periode par defaut = 28 derniers jours.

    Reutilise le schema existant (``gsc_imports`` / ``gsc_pages`` /
    ``gsc_queries``) avec ``source='api'``. Cree 2 ``import_id`` distincts
    (un pour kind=pages, un pour kind=queries) pour rester aligne avec le
    flux CSV.
    """
    if not date_to:
        date_to = date.today().isoformat()
    if not date_from:
        # GSC a un delai d'agregation de 2 jours, on demarre 30j en arriere.
        date_from = (date.today() - timedelta(days=30)).isoformat()

    init_db(log_session_id)
    started = time.monotonic()
    result = GscSyncResult(date_from=date_from, date_to=date_to, property=site_url)

    svc = _build_service()

    # 1. Pages
    try:
        pages_rows = _query_paginated(
            svc,
            site_url=site_url,
            dimensions=["page"],
            date_from=date_from,
            date_to=date_to,
        )
    except Exception as exc:
        _raise_for_403(exc, site_url)
        raise

    # 2. Queries
    try:
        queries_rows = _query_paginated(
            svc,
            site_url=site_url,
            dimensions=["query"],
            date_from=date_from,
            date_to=date_to,
        )
    except Exception as exc:
        _raise_for_403(exc, site_url)
        raise

    pages_import_id = str(uuid.uuid4())
    queries_import_id = str(uuid.uuid4())
    label = f"API sync {date_from} -> {date_to}"

    with session_db_connection(log_session_id) as conn:
        # Inserts du header (gsc_imports) avec source='api'.
        conn.execute(
            """
            INSERT INTO gsc_imports (id, source, kind, label, file_name,
                imported_at, row_count, duration_ms, warnings)
            VALUES (?, 'api', 'pages', ?, ?, CURRENT_TIMESTAMP, 0, NULL, NULL)
            """,
            (pages_import_id, label, site_url),
        )
        conn.execute(
            """
            INSERT INTO gsc_imports (id, source, kind, label, file_name,
                imported_at, row_count, duration_ms, warnings)
            VALUES (?, 'api', 'queries', ?, ?, CURRENT_TIMESTAMP, 0, NULL, NULL)
            """,
            (queries_import_id, label, site_url),
        )

        # Insert pages via COPY FROM (cf storage.bulk_insert_via_copy : 100x+
        # plus rapide qu'executemany sur DuckDB 1.5.x).
        page_records: list[tuple[Any, ...]] = []
        for row in pages_rows:
            keys = row.get("keys") or []
            if not keys:
                continue
            page_url = str(keys[0])
            path, query = _split_url(page_url)
            page_records.append(
                (
                    pages_import_id,
                    page_url,
                    path,
                    query,
                    str(url_full_hash(path, query)),
                    int(row.get("clicks") or 0),
                    int(row.get("impressions") or 0),
                    float(row.get("ctr") or 0.0),
                    float(row.get("position") or 0.0),
                )
            )
        bulk_insert_via_copy(
            conn,
            "gsc_pages",
            (
                "import_id",
                "page_url",
                "url_path",
                "url_query",
                "url_full_hash",
                "clicks",
                "impressions",
                "ctr",
                "position",
            ),
            page_records,
        )
        result.pages_rows = len(page_records)
        result.pages_import_id = pages_import_id

        # Insert queries
        query_records: list[tuple[Any, ...]] = []
        for row in queries_rows:
            keys = row.get("keys") or []
            if not keys:
                continue
            q = str(keys[0])[:500]
            query_records.append(
                (
                    queries_import_id,
                    q,
                    int(row.get("clicks") or 0),
                    int(row.get("impressions") or 0),
                    float(row.get("ctr") or 0.0),
                    float(row.get("position") or 0.0),
                )
            )
        bulk_insert_via_copy(
            conn,
            "gsc_queries",
            ("import_id", "query", "clicks", "impressions", "ctr", "position"),
            query_records,
        )
        result.queries_rows = len(query_records)
        result.queries_import_id = queries_import_id

        result.duration_ms = int((time.monotonic() - started) * 1000)

        conn.execute(
            "UPDATE gsc_imports SET row_count = ?, duration_ms = ? WHERE id = ?",
            (result.pages_rows, result.duration_ms, pages_import_id),
        )
        conn.execute(
            "UPDATE gsc_imports SET row_count = ?, duration_ms = ? WHERE id = ?",
            (result.queries_rows, result.duration_ms, queries_import_id),
        )

    log.info(
        "gsc_sync.done",
        session_id=log_session_id,
        property=site_url,
        date_from=date_from,
        date_to=date_to,
        pages=result.pages_rows,
        queries=result.queries_rows,
        duration_ms=result.duration_ms,
    )
    return result


def _raise_for_403(exc: Exception, site_url: str) -> None:
    """Detecte les 403 GSC API et les transforme en GoogleNotAuthorizedError.

    Detection robuste via ``HttpError.resp.status`` (la lib googleapiclient).
    Fallback sur le scan du message en dernier recours pour les erreurs
    enveloppees qui ne seraient pas des HttpError directs.
    """
    status_code: int | None = None
    try:
        from googleapiclient.errors import HttpError

        if isinstance(exc, HttpError):
            status_code = int(exc.resp.status)
    except ImportError:
        pass

    msg = str(exc)
    is_403 = status_code == 403 or (
        status_code is None
        and ("403" in msg or "permission" in msg.lower() or "insufficient" in msg.lower())
    )
    if is_403:
        from logs_analyzer.services.google_credentials import get_service_account_email

        sa = get_service_account_email() or "<inconnu>"
        raise GoogleNotAuthorizedError(
            f"Le Service Account {sa} n'a pas acces a la propriete "
            f"{site_url!r}. Ajoute-le manuellement dans Search Console > "
            f"Settings > Users (en 'Restricted' ca suffit). Detail: {msg[:200]}"
        ) from exc
