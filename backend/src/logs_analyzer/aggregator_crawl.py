"""Aggregator des croisements logs x crawl (Phase A/B du plan Botify).

Toutes les fonctions sont read-only et opèrent sur la session DuckDB
courante. Elles supposent que la migration 0006 a été appliquée et qu'au
moins un import CrawlObserver est présent dans la session.

Fonctions principales :

- :func:`crawl_import_summary` : récap rapide de l'import.
- :func:`crawl_logs_coverage` : couverture URLs vues / crawl / sitemap.
- :func:`depth_vs_bot_hits` : distribution profondeur x hits bot.
- :func:`pagerank_vs_bot_hits` : buckets PageRank x hits bot.
- :func:`indexability_waste` : hits bot sur pages non-indexables.
- :func:`canonical_waste` : hits bot sur pages canonical non-self.
- :func:`status_waste_by_crawl_status` : hits bot par status crawl (3xx/4xx/5xx).
- :func:`crawl_orphans` : pages crawlées jamais vues dans logs.
- :func:`log_orphans` : URLs vues dans logs jamais crawlées.

Convention ``bot_family`` : valeur exacte stockée dans ``log_hits.bot_family``
(ex. ``googlebot``, ``bingbot``...). ``None`` ou ``"all"`` = tous bots.
"""

from __future__ import annotations

from typing import Any

from logs_analyzer.storage import db_exists, query_dict


def _bot_filter(bot_family: str | None) -> tuple[str, tuple[Any, ...]]:
    """Construit le ``WHERE bot_family = ?`` sécurisé."""
    if bot_family in (None, "", "all"):
        return "", ()
    return "AND bot_family = ?", (bot_family,)


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------


def crawl_import_summary(session_id: str) -> dict[str, Any] | None:
    """Renvoie le dernier import + ses counts. ``None`` si aucun."""
    if not db_exists(session_id):
        return None
    rows = query_dict(
        session_id,
        """
        SELECT
            id, external_source, external_session_id, label,
            imported_at, pages_count, links_count, robots_count,
            sitemaps_count, sitemap_urls_count, warnings_count, duration_ms
        FROM crawl_imports
        ORDER BY imported_at DESC
        LIMIT 1
        """,
    )
    if not rows:
        return None
    row = rows[0]
    if row.get("imported_at") is not None:
        row["imported_at"] = row["imported_at"].isoformat()
    return row


# ---------------------------------------------------------------------------
# Coverage
# ---------------------------------------------------------------------------


def crawl_logs_coverage(
    session_id: str,
    *,
    bot_family: str | None = "googlebot",
) -> dict[str, int]:
    """Couverture URLs : logs / crawl / sitemap, et croisements.

    Renvoie un dict :
    ``in_logs_only``, ``in_crawl_only``, ``in_both``, ``in_sitemap``,
    ``in_sitemap_and_crawl``, ``in_sitemap_and_logs``, ``in_all_three``.

    Tous les comptes sont en URLs distinctes (par ``url_full_hash``).
    Le filtre ``bot_family`` ne s'applique qu'aux ``log_hits``.
    """
    if not db_exists(session_id):
        return {}
    bot_clause, params = _bot_filter(bot_family)
    rows = query_dict(
        session_id,
        f"""
        WITH logs AS (
            SELECT DISTINCT url_full_hash
            FROM log_hits
            WHERE 1=1 {bot_clause}
        ),
        crawl AS (
            SELECT DISTINCT url_full_hash FROM crawl_pages
        ),
        sm AS (
            SELECT DISTINCT url_full_hash FROM crawl_sitemap_urls
            UNION
            SELECT DISTINCT url_full_hash FROM sitemap_urls
        ),
        u AS (
            SELECT url_full_hash, TRUE AS in_logs, FALSE AS in_crawl, FALSE AS in_sm FROM logs
            UNION ALL
            SELECT url_full_hash, FALSE, TRUE, FALSE FROM crawl
            UNION ALL
            SELECT url_full_hash, FALSE, FALSE, TRUE FROM sm
        ),
        agg AS (
            SELECT url_full_hash,
                   MAX(CAST(in_logs AS INT))::BOOLEAN  AS in_logs,
                   MAX(CAST(in_crawl AS INT))::BOOLEAN AS in_crawl,
                   MAX(CAST(in_sm AS INT))::BOOLEAN    AS in_sm
            FROM u GROUP BY url_full_hash
        )
        SELECT
            SUM(CASE WHEN in_logs AND NOT in_crawl THEN 1 ELSE 0 END) AS in_logs_only,
            SUM(CASE WHEN in_crawl AND NOT in_logs THEN 1 ELSE 0 END) AS in_crawl_only,
            SUM(CASE WHEN in_logs AND in_crawl THEN 1 ELSE 0 END) AS in_both,
            SUM(CASE WHEN in_sm THEN 1 ELSE 0 END) AS in_sitemap,
            SUM(CASE WHEN in_sm AND in_crawl THEN 1 ELSE 0 END) AS in_sitemap_and_crawl,
            SUM(CASE WHEN in_sm AND in_logs THEN 1 ELSE 0 END) AS in_sitemap_and_logs,
            SUM(CASE WHEN in_sm AND in_logs AND in_crawl THEN 1 ELSE 0 END) AS in_all_three,
            COUNT(*) AS total_distinct_urls
        FROM agg
        """,  # noqa: S608
        params,
    )
    if not rows:
        return {}
    out = rows[0]
    return {k: int(v or 0) for k, v in out.items()}


# ---------------------------------------------------------------------------
# Depth / PageRank
# ---------------------------------------------------------------------------


def depth_vs_bot_hits(
    session_id: str,
    *,
    bot_family: str | None = "googlebot",
) -> list[dict[str, Any]]:
    """Pour chaque profondeur (depth), nombre d'URLs et hits du bot."""
    if not db_exists(session_id):
        return []
    bot_clause, params = _bot_filter(bot_family)
    return query_dict(
        session_id,
        f"""
        SELECT
            cp.depth AS depth,
            COUNT(DISTINCT cp.url_full_hash) AS urls,
            COALESCE(SUM(h.hits), 0) AS hits,
            ROUND(
                COALESCE(SUM(h.hits), 0)::DOUBLE
                / NULLIF(COUNT(DISTINCT cp.url_full_hash), 0),
                2
            ) AS avg_hits_per_url
        FROM crawl_pages cp
        LEFT JOIN (
            SELECT url_full_hash, COUNT(*) AS hits
            FROM log_hits
            WHERE 1=1 {bot_clause}
            GROUP BY url_full_hash
        ) h USING (url_full_hash)
        WHERE cp.depth IS NOT NULL
        GROUP BY cp.depth
        ORDER BY cp.depth ASC
        """,  # noqa: S608
        params,
    )


def pagerank_vs_bot_hits(
    session_id: str,
    *,
    bot_family: str | None = "googlebot",
    buckets: int = 10,
) -> list[dict[str, Any]]:
    """Buckets de PageRank (déciles approximés) x hits bot."""
    if not db_exists(session_id):
        return []
    if buckets < 2:
        buckets = 2
    bot_clause, params = _bot_filter(bot_family)
    # NTILE pour bucketiser le pagerank des pages crawlées,
    # puis somme des hits par bucket.
    return query_dict(
        session_id,
        f"""
        WITH ranked AS (
            SELECT
                cp.url_full_hash,
                cp.pagerank,
                NTILE({int(buckets)}) OVER (ORDER BY cp.pagerank ASC) AS bucket
            FROM crawl_pages cp
            WHERE cp.pagerank IS NOT NULL
        ),
        h AS (
            SELECT url_full_hash, COUNT(*) AS hits
            FROM log_hits
            WHERE 1=1 {bot_clause}
            GROUP BY url_full_hash
        )
        SELECT
            r.bucket AS bucket,
            ROUND(MIN(r.pagerank), 6) AS pagerank_min,
            ROUND(MAX(r.pagerank), 6) AS pagerank_max,
            COUNT(DISTINCT r.url_full_hash) AS urls,
            COALESCE(SUM(h.hits), 0) AS hits,
            ROUND(
                COALESCE(SUM(h.hits), 0)::DOUBLE
                / NULLIF(COUNT(DISTINCT r.url_full_hash), 0),
                2
            ) AS avg_hits_per_url
        FROM ranked r
        LEFT JOIN h USING (url_full_hash)
        GROUP BY r.bucket
        ORDER BY r.bucket ASC
        """,  # noqa: S608
        params,
    )


# ---------------------------------------------------------------------------
# Waste
# ---------------------------------------------------------------------------


def indexability_waste(
    session_id: str,
    *,
    bot_family: str | None = "googlebot",
    limit: int = 200,
) -> list[dict[str, Any]]:
    """Pages non-indexables qui consomment du budget crawl bot."""
    if not db_exists(session_id):
        return []
    bot_clause, params = _bot_filter(bot_family)
    return query_dict(
        session_id,
        f"""
        SELECT
            cp.url AS url,
            cp.crawl_status AS crawl_status,
            cp.index_reason AS index_reason,
            cp.canonical_is_self AS canonical_is_self,
            COUNT(h.url_full_hash) AS hits
        FROM crawl_pages cp
        JOIN log_hits h
          ON h.url_full_hash = cp.url_full_hash
         {bot_clause}
        WHERE cp.is_indexable = FALSE
        GROUP BY cp.url, cp.crawl_status, cp.index_reason, cp.canonical_is_self
        HAVING COUNT(h.url_full_hash) > 0
        ORDER BY hits DESC
        LIMIT ?
        """,  # noqa: S608
        (*params, int(limit)),
    )


def canonical_waste(
    session_id: str,
    *,
    bot_family: str | None = "googlebot",
    limit: int = 200,
) -> list[dict[str, Any]]:
    """Pages canonical non-self consommant du budget crawl."""
    if not db_exists(session_id):
        return []
    bot_clause, params = _bot_filter(bot_family)
    return query_dict(
        session_id,
        f"""
        SELECT
            cp.url AS url,
            cp.canonical AS canonical,
            COUNT(h.url_full_hash) AS hits
        FROM crawl_pages cp
        JOIN log_hits h
          ON h.url_full_hash = cp.url_full_hash
         {bot_clause}
        WHERE cp.canonical_is_self = FALSE
          AND cp.canonical IS NOT NULL
        GROUP BY cp.url, cp.canonical
        HAVING COUNT(h.url_full_hash) > 0
        ORDER BY hits DESC
        LIMIT ?
        """,  # noqa: S608
        (*params, int(limit)),
    )


def status_waste_by_crawl_status(
    session_id: str,
    *,
    bot_family: str | None = "googlebot",
) -> list[dict[str, Any]]:
    """Hits bot regroupés par status code observé au crawl (3xx/4xx/5xx)."""
    if not db_exists(session_id):
        return []
    bot_clause, params = _bot_filter(bot_family)
    return query_dict(
        session_id,
        f"""
        SELECT
            cp.crawl_status AS crawl_status,
            COUNT(DISTINCT cp.url_full_hash) AS urls,
            COUNT(h.url_full_hash) AS hits
        FROM crawl_pages cp
        LEFT JOIN log_hits h
          ON h.url_full_hash = cp.url_full_hash
         {bot_clause}
        WHERE cp.crawl_status IS NOT NULL
        GROUP BY cp.crawl_status
        ORDER BY hits DESC
        """,  # noqa: S608
        params,
    )


# ---------------------------------------------------------------------------
# Orphans
# ---------------------------------------------------------------------------


def crawl_orphans(
    session_id: str,
    *,
    bot_family: str | None = "googlebot",
    limit: int = 200,
) -> list[dict[str, Any]]:
    """Pages présentes au crawl mais jamais vues dans les logs (du bot ciblé)."""
    if not db_exists(session_id):
        return []
    bot_clause, params = _bot_filter(bot_family)
    return query_dict(
        session_id,
        f"""
        SELECT
            cp.url AS url,
            cp.depth AS depth,
            cp.pagerank AS pagerank,
            cp.is_indexable AS is_indexable
        FROM crawl_pages cp
        WHERE NOT EXISTS (
            SELECT 1 FROM log_hits h
            WHERE h.url_full_hash = cp.url_full_hash
              {bot_clause}
        )
        ORDER BY cp.pagerank DESC NULLS LAST, cp.depth ASC NULLS LAST
        LIMIT ?
        """,  # noqa: S608
        (*params, int(limit)),
    )


def log_orphans(
    session_id: str,
    *,
    bot_family: str | None = "googlebot",
    limit: int = 200,
) -> list[dict[str, Any]]:
    """URLs vues dans les logs (bot ciblé) mais absentes du crawl."""
    if not db_exists(session_id):
        return []
    bot_clause, params = _bot_filter(bot_family)
    return query_dict(
        session_id,
        f"""
        SELECT
            ANY_VALUE(h.url_path) AS url_path,
            ANY_VALUE(h.url_query) AS url_query,
            COUNT(*) AS hits,
            MAX(h.ts) AS last_hit
        FROM log_hits h
        WHERE NOT EXISTS (
            SELECT 1 FROM crawl_pages cp
            WHERE cp.url_full_hash = h.url_full_hash
        )
        {bot_clause}
        GROUP BY h.url_full_hash
        ORDER BY hits DESC
        LIMIT ?
        """,  # noqa: S608
        (*params, int(limit)),
    )


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------


def template_crawl_ratio(
    session_id: str,
    *,
    bot_family: str | None = "googlebot",
) -> list[dict[str, Any]]:
    """Pour chaque template (déduit de ``log_hits.page_template``),
    compte le nombre d'URLs au crawl et les hits bot.

    Si l'enrichissement template n'a pas été fait, renvoie une seule
    ligne ``template = NULL``.
    """
    if not db_exists(session_id):
        return []
    bot_clause, params = _bot_filter(bot_family)
    return query_dict(
        session_id,
        f"""
        WITH tpl AS (
            SELECT url_full_hash, ANY_VALUE(page_template) AS page_template
            FROM log_hits
            GROUP BY url_full_hash
        )
        SELECT
            tpl.page_template AS template,
            COUNT(DISTINCT cp.url_full_hash) AS crawl_urls,
            COUNT(h.url_full_hash) AS hits
        FROM crawl_pages cp
        LEFT JOIN tpl USING (url_full_hash)
        LEFT JOIN log_hits h
          ON h.url_full_hash = cp.url_full_hash
         {bot_clause}
        GROUP BY tpl.page_template
        ORDER BY hits DESC NULLS LAST
        """,  # noqa: S608
        params,
    )
