"""Service d'import d'un export CrawlObserver (JSONL gzip) — Phase A.

CrawlObserver expose ``GET /api/sessions/{id}/export`` qui renvoie un
fichier ``.jsonl.gz`` ou chaque ligne est un record typé :

    {"t":"meta",       "v":1, "session": {...}}
    {"t":"page",       "d": {...}}
    {"t":"link",       "d": {...}}
    {"t":"robots",     "d": {...}}
    {"t":"sitemap",    "d": {...}}
    {"t":"sitemap_url","d": {...}}

L'import streame le fichier (jamais d'``readlines()``) et insère par
batch dans les tables DuckDB ``crawl_pages`` / ``crawl_links`` /
``crawl_robots`` / ``crawl_sitemaps`` / ``crawl_sitemap_urls`` (cf.
migration 0006).

Import du crawl de référence CrawlObserver (phase A).
"""

from __future__ import annotations

import gzip
import json
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import structlog

from logs_analyzer.storage import (
    init_db,
    session_db_connection,
    url_full_hash,
)

log = structlog.get_logger()


# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------


KNOWN_TYPES: frozenset[str] = frozenset(
    {"meta", "page", "link", "robots", "sitemap", "sitemap_url"}
)
PAGE_BATCH = 1000
LINK_BATCH = 5000
SITEMAP_URL_BATCH = 5000


# ---------------------------------------------------------------------------
# Result
# ---------------------------------------------------------------------------


@dataclass
class CrawlObserverImportResult:
    import_id: str
    pages: int = 0
    links: int = 0
    robots: int = 0
    sitemaps: int = 0
    sitemap_urls: int = 0
    unknown_records: int = 0
    invalid_records: int = 0
    duration_ms: int = 0
    external_session_id: str | None = None
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "import_id": self.import_id,
            "pages": self.pages,
            "links": self.links,
            "robots": self.robots,
            "sitemaps": self.sitemaps,
            "sitemap_urls": self.sitemap_urls,
            "unknown_records": self.unknown_records,
            "invalid_records": self.invalid_records,
            "duration_ms": self.duration_ms,
            "external_session_id": self.external_session_id,
            "warnings": self.warnings[:50],
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _open_jsonl(path: Path) -> Iterator[bytes]:
    """Ouvre le fichier comme stream binaire ligne-à-ligne.

    Détecte gzip via l'extension ``.gz``. Pour les autres formats on lit
    en texte brut (utile en tests et si l'utilisateur a déjà décompressé).
    """
    if path.suffix == ".gz" or path.name.endswith(".jsonl.gz"):
        return iter(gzip.open(path, "rb"))
    return iter(open(path, "rb"))


def _parse_ts(value: Any) -> datetime | None:
    """Parse timestamp ISO ('2024-01-02T03:04:05Z' ou avec offset)."""
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    s = str(value).strip()
    if not s or s.startswith("0001-01-01"):  # zero-value Go time
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def _split_url(url: str) -> tuple[str, str]:
    parts = urlsplit(url)
    return parts.path or "/", parts.query or ""


def _json_or_none(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, list) and not value:
        return None
    try:
        return json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        return None


def _truncate(value: Any, n: int) -> str | None:
    if value is None:
        return None
    s = str(value)
    return s[:n] if len(s) > n else s


# ---------------------------------------------------------------------------
# Import principal
# ---------------------------------------------------------------------------


def import_crawlobserver_export(
    *,
    log_session_id: str,
    file_path: Path,
    label: str | None = None,
    external_session_id: str | None = None,
    replace_existing: bool = True,
) -> CrawlObserverImportResult:
    """Importe un export CrawlObserver dans la session DuckDB.

    Streame le fichier ligne par ligne, batch insert. Ne charge jamais
    tout le fichier en mémoire.

    Args:
        log_session_id: UUID de la session ``logs-analyzer`` cible.
        file_path: chemin du fichier ``.jsonl`` ou ``.jsonl.gz``.
        label: libellé optionnel pour identifier l'import dans l'UI.
        external_session_id: ID de la session CrawlObserver d'origine.
            Si ``None``, sera renseigné depuis le record ``meta`` si présent.
        replace_existing: si ``True``, supprime tout import précédent dans
            la session avant l'insert (mode V1, le plus simple). Si
            ``False``, accumule (utile pour ingestion multi-crawl).
    """
    init_db(log_session_id)
    started = time.monotonic()
    import_id = str(uuid.uuid4())
    result = CrawlObserverImportResult(
        import_id=import_id,
        external_session_id=external_session_id,
    )

    page_buf: list[tuple[Any, ...]] = []
    link_buf: list[tuple[Any, ...]] = []
    sitemap_url_buf: list[tuple[Any, ...]] = []
    robots_buf: list[tuple[Any, ...]] = []
    sitemap_buf: list[tuple[Any, ...]] = []

    with session_db_connection(log_session_id) as conn:
        if replace_existing:
            # On purge tout l'historique d'imports précédent dans cette
            # session. Comportement V1 documenté.
            for table in (
                "crawl_pages",
                "crawl_links",
                "crawl_robots",
                "crawl_sitemaps",
                "crawl_sitemap_urls",
                "crawl_imports",
            ):
                conn.execute(f"DELETE FROM {table};")  # noqa: S608

        conn.execute(
            """
            INSERT INTO crawl_imports (
                id, external_source, external_session_id, label,
                imported_at, pages_count, links_count, robots_count,
                sitemaps_count, sitemap_urls_count, warnings_count, duration_ms
            ) VALUES (?, 'crawlobserver', ?, ?, CURRENT_TIMESTAMP,
                      0, 0, 0, 0, 0, 0, NULL)
            """,
            (import_id, external_session_id, label),
        )

        def _flush_pages() -> None:
            if not page_buf:
                return
            conn.executemany(
                """
                INSERT INTO crawl_pages (
                    import_id, url, url_path, url_query, url_full_hash,
                    final_url, crawl_status, content_type,
                    title, title_length, canonical, canonical_is_self,
                    is_indexable, index_reason, meta_robots,
                    meta_description, meta_desc_length,
                    h1_json, h2_json,
                    word_count, internal_links_out, external_links_out,
                    images_count, images_no_alt, schema_types_json,
                    lang, og_title, og_description, og_image,
                    x_robots_tag, content_encoding,
                    body_size, fetch_duration_ms,
                    depth, found_on, pagerank, error, crawled_at
                ) VALUES (
                    ?,?,?,?,?, ?,?,?, ?,?,?,?, ?,?,?, ?,?, ?,?,
                    ?,?,?, ?,?,?, ?,?,?,?, ?,?, ?,?, ?,?,?,?,?
                )
                """,
                page_buf,
            )
            page_buf.clear()

        def _flush_links() -> None:
            if not link_buf:
                return
            conn.executemany(
                """
                INSERT INTO crawl_links (
                    import_id, source_url, target_url,
                    source_url_hash, target_url_hash,
                    anchor_text, rel, is_internal, tag, crawled_at
                ) VALUES (?,?,?, ?,?, ?,?,?,?,?)
                """,
                link_buf,
            )
            link_buf.clear()

        def _flush_sitemap_urls() -> None:
            if not sitemap_url_buf:
                return
            conn.executemany(
                """
                INSERT INTO crawl_sitemap_urls (
                    import_id, sitemap_url, loc,
                    url_path, url_query, url_full_hash,
                    lastmod, changefreq, priority
                ) VALUES (?,?,?, ?,?,?, ?,?,?)
                """,
                sitemap_url_buf,
            )
            sitemap_url_buf.clear()

        # ------------------------------------------------------------------
        # Stream
        # ------------------------------------------------------------------
        for raw_line in _open_jsonl(file_path):
            if not raw_line.strip():
                continue
            try:
                rec = json.loads(raw_line)
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                result.invalid_records += 1
                if len(result.warnings) < 50:
                    result.warnings.append(f"json: {exc!s}"[:200])
                continue

            rtype = rec.get("t")
            if rtype not in KNOWN_TYPES:
                result.unknown_records += 1
                continue

            if rtype == "meta":
                sess = rec.get("session") or {}
                ext_id = sess.get("id")
                if ext_id and not result.external_session_id:
                    result.external_session_id = str(ext_id)
                continue

            data = rec.get("d")
            if not isinstance(data, dict):
                result.invalid_records += 1
                continue

            if rtype == "page":
                url = str(data.get("url") or "").strip()
                if not url:
                    result.invalid_records += 1
                    continue
                path, query = _split_url(url)
                page_buf.append(
                    (
                        import_id,
                        url,
                        path,
                        query,
                        url_full_hash(path, query),
                        data.get("final_url") or None,
                        data.get("status_code"),
                        _truncate(data.get("content_type"), 200),
                        _truncate(data.get("title"), 1000),
                        data.get("title_length"),
                        data.get("canonical") or None,
                        data.get("canonical_is_self"),
                        data.get("is_indexable"),
                        _truncate(data.get("index_reason"), 200),
                        _truncate(data.get("meta_robots"), 200),
                        _truncate(data.get("meta_description"), 2000),
                        data.get("meta_desc_length"),
                        _json_or_none(data.get("h1")),
                        _json_or_none(data.get("h2")),
                        data.get("word_count"),
                        data.get("internal_links_out"),
                        data.get("external_links_out"),
                        data.get("images_count"),
                        data.get("images_no_alt"),
                        _json_or_none(data.get("schema_types")),
                        _truncate(data.get("lang"), 50),
                        _truncate(data.get("og_title"), 1000),
                        _truncate(data.get("og_description"), 2000),
                        data.get("og_image") or None,
                        _truncate(data.get("x_robots_tag"), 200),
                        _truncate(data.get("content_encoding"), 50),
                        data.get("body_size"),
                        data.get("fetch_duration_ms"),
                        data.get("depth"),
                        data.get("found_on") or None,
                        data.get("pagerank"),
                        _truncate(data.get("error"), 500),
                        _parse_ts(data.get("crawled_at")),
                    )
                )
                result.pages += 1
                if len(page_buf) >= PAGE_BATCH:
                    _flush_pages()

            elif rtype == "link":
                src = str(data.get("source_url") or "").strip()
                tgt = str(data.get("target_url") or "").strip()
                if not src or not tgt:
                    result.invalid_records += 1
                    continue
                src_path, src_query = _split_url(src)
                tgt_path, tgt_query = _split_url(tgt)
                link_buf.append(
                    (
                        import_id,
                        src,
                        tgt,
                        url_full_hash(src_path, src_query),
                        url_full_hash(tgt_path, tgt_query),
                        _truncate(data.get("anchor_text"), 500),
                        _truncate(data.get("rel"), 100),
                        data.get("is_internal"),
                        _truncate(data.get("tag"), 50),
                        _parse_ts(data.get("crawled_at")),
                    )
                )
                result.links += 1
                if len(link_buf) >= LINK_BATCH:
                    _flush_links()

            elif rtype == "robots":
                robots_buf.append(
                    (
                        import_id,
                        _truncate(data.get("host"), 500) or "",
                        data.get("status_code"),
                        data.get("content"),
                        _parse_ts(data.get("fetched_at")),
                    )
                )
                result.robots += 1

            elif rtype == "sitemap":
                sitemap_buf.append(
                    (
                        import_id,
                        str(data.get("url") or "").strip(),
                        _truncate(data.get("type"), 50),
                        data.get("url_count"),
                        data.get("parent_url") or None,
                        data.get("status_code"),
                        _parse_ts(data.get("fetched_at")),
                    )
                )
                result.sitemaps += 1

            elif rtype == "sitemap_url":
                loc = str(data.get("loc") or "").strip()
                if not loc:
                    result.invalid_records += 1
                    continue
                path, query = _split_url(loc)
                sitemap_url_buf.append(
                    (
                        import_id,
                        str(data.get("sitemap_url") or "").strip(),
                        loc,
                        path,
                        query,
                        url_full_hash(path, query),
                        _truncate(data.get("lastmod"), 50),
                        _truncate(data.get("changefreq"), 50),
                        _truncate(data.get("priority"), 10),
                    )
                )
                result.sitemap_urls += 1
                if len(sitemap_url_buf) >= SITEMAP_URL_BATCH:
                    _flush_sitemap_urls()

        # Flush résiduels
        _flush_pages()
        _flush_links()
        _flush_sitemap_urls()
        if robots_buf:
            conn.executemany(
                """
                INSERT INTO crawl_robots
                    (import_id, host, status_code, content, fetched_at)
                VALUES (?,?,?,?,?)
                """,
                robots_buf,
            )
            robots_buf.clear()
        if sitemap_buf:
            conn.executemany(
                """
                INSERT INTO crawl_sitemaps
                    (import_id, url, type, url_count, parent_url, status_code, fetched_at)
                VALUES (?,?,?,?,?,?,?)
                """,
                sitemap_buf,
            )
            sitemap_buf.clear()

        # Update counts du record crawl_imports.
        result.duration_ms = int((time.monotonic() - started) * 1000)
        conn.execute(
            """
            UPDATE crawl_imports SET
                external_session_id = ?,
                pages_count = ?,
                links_count = ?,
                robots_count = ?,
                sitemaps_count = ?,
                sitemap_urls_count = ?,
                warnings_count = ?,
                duration_ms = ?
            WHERE id = ?
            """,
            (
                result.external_session_id,
                result.pages,
                result.links,
                result.robots,
                result.sitemaps,
                result.sitemap_urls,
                result.invalid_records + result.unknown_records,
                result.duration_ms,
                import_id,
            ),
        )

    log.info(
        "crawlobserver.import_done",
        session_id=log_session_id,
        import_id=import_id,
        pages=result.pages,
        links=result.links,
        robots=result.robots,
        sitemaps=result.sitemaps,
        sitemap_urls=result.sitemap_urls,
        invalid=result.invalid_records,
        unknown=result.unknown_records,
        duration_ms=result.duration_ms,
    )
    return result


# ---------------------------------------------------------------------------
# Listing
# ---------------------------------------------------------------------------


def list_imports(log_session_id: str) -> list[dict[str, Any]]:
    """Liste les imports CrawlObserver présents dans la session."""
    init_db(log_session_id)
    with session_db_connection(log_session_id, read_only=True) as conn:
        cur = conn.execute(
            """
            SELECT
                id, external_source, external_session_id, label,
                imported_at, pages_count, links_count, robots_count,
                sitemaps_count, sitemap_urls_count, warnings_count, duration_ms
            FROM crawl_imports
            ORDER BY imported_at DESC
            """
        )
        cols = [d[0] for d in cur.description] if cur.description else []
        return [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]
