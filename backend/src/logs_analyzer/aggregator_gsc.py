"""Aggregator GSC × logs × crawl (Phase E).

Toutes les fonctions sont read-only. Hypothèses :
- ``gsc_pages`` peuplée par ``services/gsc_import.py``.
- ``log_hits`` rempli par l'ingest standard.
- ``crawl_pages`` peuplée par CrawlObserver import (optionnelle —
  ``high_pr_low_impressions`` retourne [] si absent).
"""

from __future__ import annotations

from typing import Any

from logs_analyzer.storage import db_exists, query_dict


def _bot_filter(bot_family: str | None) -> tuple[str, tuple[Any, ...]]:
    if bot_family in (None, "", "all"):
        return "", ()
    return "AND bot_family = ?", (bot_family,)


# ---------------------------------------------------------------------------
# Summary / overlap
# ---------------------------------------------------------------------------


def gsc_overlap(
    session_id: str,
    *,
    bot_family: str | None = "googlebot",
) -> dict[str, int]:
    """URLs distinctes en GSC vs logs (bot ciblé) vs crawl.

    Renvoie ``{gsc_only, gsc_and_logs, gsc_and_crawl, gsc_in_all,
    gsc_total, logs_total, crawl_total}``.
    """
    if not db_exists(session_id):
        return {}
    bot_clause, params = _bot_filter(bot_family)
    rows = query_dict(
        session_id,
        f"""
        WITH gsc AS (
            SELECT DISTINCT url_full_hash FROM gsc_pages
        ),
        logs AS (
            SELECT DISTINCT url_full_hash FROM log_hits
            WHERE 1=1 {bot_clause}
        ),
        crawl AS (
            SELECT DISTINCT url_full_hash FROM crawl_pages
        )
        SELECT
            (SELECT COUNT(*) FROM gsc) AS gsc_total,
            (SELECT COUNT(*) FROM logs) AS logs_total,
            (SELECT COUNT(*) FROM crawl) AS crawl_total,
            (SELECT COUNT(*) FROM gsc g
             WHERE NOT EXISTS (SELECT 1 FROM logs l WHERE l.url_full_hash = g.url_full_hash)
               AND NOT EXISTS (SELECT 1 FROM crawl c WHERE c.url_full_hash = g.url_full_hash)
            ) AS gsc_only,
            (SELECT COUNT(*) FROM gsc g
             JOIN logs l USING (url_full_hash)
            ) AS gsc_and_logs,
            (SELECT COUNT(*) FROM gsc g
             JOIN crawl c USING (url_full_hash)
            ) AS gsc_and_crawl,
            (SELECT COUNT(*) FROM gsc g
             JOIN logs l USING (url_full_hash)
             JOIN crawl c USING (url_full_hash)
            ) AS gsc_in_all
        """,  # noqa: S608
        params,
    )
    if not rows:
        return {}
    out = rows[0]
    return {k: int(v or 0) for k, v in out.items()}


# ---------------------------------------------------------------------------
# Opportunities
# ---------------------------------------------------------------------------


def pages_with_impressions_no_crawl(
    session_id: str,
    *,
    bot_family: str | None = "googlebot",
    limit: int = 100,
    min_impressions: int = 10,
) -> list[dict[str, Any]]:
    """Pages avec impressions GSC mais aucun hit du bot dans les logs."""
    if not db_exists(session_id):
        return []
    bot_clause, params = _bot_filter(bot_family)
    return query_dict(
        session_id,
        f"""
        WITH gsc_agg AS (
            SELECT page_url, url_full_hash,
                   SUM(clicks) AS clicks,
                   SUM(impressions) AS impressions,
                   AVG(position) AS position
            FROM gsc_pages
            GROUP BY page_url, url_full_hash
        )
        SELECT
            g.page_url AS page_url,
            g.clicks AS clicks,
            g.impressions AS impressions,
            ROUND(g.position, 1) AS position
        FROM gsc_agg g
        WHERE g.impressions >= ?
          AND NOT EXISTS (
            SELECT 1 FROM log_hits h
            WHERE h.url_full_hash = g.url_full_hash
              {bot_clause}
          )
        ORDER BY g.impressions DESC
        LIMIT ?
        """,  # noqa: S608
        (int(min_impressions), *params, int(limit)),
    )


def pages_crawled_no_clicks(
    session_id: str,
    *,
    bot_family: str | None = "googlebot",
    limit: int = 100,
    min_bot_hits: int = 1,
) -> list[dict[str, Any]]:
    """Pages crawlées par le bot mais 0 clic GSC.

    Si une page n'est pas dans gsc_pages (jamais une impression), on la
    considère aussi comme "no-clicks" — utile pour identifier les
    pages crawlées qui n'apportent aucune visibilité.
    """
    if not db_exists(session_id):
        return []
    bot_clause, params = _bot_filter(bot_family)
    return query_dict(
        session_id,
        f"""
        WITH bot_urls AS (
            SELECT
                url_full_hash,
                ANY_VALUE(url_path) AS url_path,
                COUNT(*) AS hits
            FROM log_hits
            WHERE 1=1 {bot_clause}
            GROUP BY url_full_hash
            HAVING COUNT(*) >= ?
        ),
        gsc_agg AS (
            SELECT url_full_hash,
                   ANY_VALUE(page_url) AS page_url,
                   SUM(clicks) AS clicks,
                   SUM(impressions) AS impressions
            FROM gsc_pages
            GROUP BY url_full_hash
        )
        SELECT
            COALESCE(g.page_url, b.url_path) AS url,
            b.hits AS hits,
            COALESCE(g.clicks, 0) AS clicks,
            COALESCE(g.impressions, 0) AS impressions
        FROM bot_urls b
        LEFT JOIN gsc_agg g USING (url_full_hash)
        WHERE COALESCE(g.clicks, 0) = 0
        ORDER BY b.hits DESC
        LIMIT ?
        """,  # noqa: S608
        (*params, int(min_bot_hits), int(limit)),
    )


def high_pagerank_low_impressions(
    session_id: str,
    *,
    limit: int = 100,
    pagerank_quantile: float = 0.7,
    max_impressions: int = 10,
) -> list[dict[str, Any]]:
    """Pages crawl PR > quantile mais GSC impressions < seuil.

    Renvoie [] si ``crawl_pages`` ou ``gsc_pages`` est vide.
    """
    if not db_exists(session_id):
        return []
    return query_dict(
        session_id,
        """
        WITH ranked AS (
            SELECT url_full_hash, url, pagerank,
                   PERCENT_RANK() OVER (ORDER BY pagerank ASC) AS pr_rank
            FROM crawl_pages
            WHERE pagerank IS NOT NULL
        ),
        gsc_agg AS (
            SELECT url_full_hash,
                   SUM(clicks) AS clicks,
                   SUM(impressions) AS impressions
            FROM gsc_pages
            GROUP BY url_full_hash
        )
        SELECT
            r.url AS url,
            ROUND(r.pagerank, 6) AS pagerank,
            COALESCE(g.impressions, 0) AS impressions,
            COALESCE(g.clicks, 0) AS clicks
        FROM ranked r
        LEFT JOIN gsc_agg g USING (url_full_hash)
        WHERE r.pr_rank >= ?
          AND COALESCE(g.impressions, 0) <= ?
        ORDER BY r.pagerank DESC
        LIMIT ?
        """,
        (float(pagerank_quantile), int(max_impressions), int(limit)),
    )


# ---------------------------------------------------------------------------
# Queries
# ---------------------------------------------------------------------------


def seo_impact_summary(
    session_id: str,
    *,
    bot_family: str | None = "googlebot",
) -> dict[str, Any]:
    """T-B-51 — vue resume "logs x GSC" en un appel.

    Mesure : sur l'ensemble des URLs crawlees par ``bot_family`` (Googlebot
    par defaut), combien recoivent au moins 1 clic GSC ? Combien sont du
    "wasted crawl" (bot insiste, zero visibilite organique) ? La valeur
    produit est le ratio + le volume absolu : c'est le seul KPI demande
    explicitement par l'acceptance T-B-51.

    Retourne 0 partout si la session n'a pas de DB ou que ``gsc_pages``
    est vide.
    """
    if not db_exists(session_id):
        return _empty_seo_impact()
    bot_clause, params = _bot_filter(bot_family)
    rows = query_dict(
        session_id,
        f"""
        WITH bot_urls AS (
            SELECT url_full_hash, COUNT(*) AS hits
            FROM log_hits
            WHERE 1=1 {bot_clause}
            GROUP BY url_full_hash
        ),
        gsc_agg AS (
            SELECT url_full_hash,
                   SUM(clicks) AS clicks,
                   SUM(impressions) AS impressions
            FROM gsc_pages
            GROUP BY url_full_hash
        ),
        joined AS (
            SELECT
                b.url_full_hash,
                b.hits,
                COALESCE(g.clicks, 0) AS clicks,
                COALESCE(g.impressions, 0) AS impressions
            FROM bot_urls b
            LEFT JOIN gsc_agg g USING (url_full_hash)
        )
        SELECT
            COUNT(*) AS bot_urls,
            SUM(hits) AS bot_hits,
            SUM(CASE WHEN clicks > 0 THEN 1 ELSE 0 END) AS urls_with_clicks,
            SUM(CASE WHEN clicks = 0 THEN 1 ELSE 0 END) AS wasted_crawl_urls,
            SUM(clicks) AS total_clicks,
            SUM(impressions) AS total_impressions
        FROM joined
        """,  # noqa: S608
        params,
    )
    if not rows:
        return _empty_seo_impact()
    out = rows[0]
    bot_urls = int(out.get("bot_urls") or 0)
    wasted = int(out.get("wasted_crawl_urls") or 0)
    return {
        "bot_urls": bot_urls,
        "bot_hits": int(out.get("bot_hits") or 0),
        "urls_with_clicks": int(out.get("urls_with_clicks") or 0),
        "wasted_crawl_urls": wasted,
        # Ratio en [0, 1], None si pas de bot_urls (eviter ZeroDivision et
        # un faux "100% wasted" sur une session vide).
        "wasted_crawl_ratio": round(wasted / bot_urls, 4) if bot_urls else None,
        "total_clicks": int(out.get("total_clicks") or 0),
        "total_impressions": int(out.get("total_impressions") or 0),
    }


def _empty_seo_impact() -> dict[str, Any]:
    return {
        "bot_urls": 0,
        "bot_hits": 0,
        "urls_with_clicks": 0,
        "wasted_crawl_urls": 0,
        "wasted_crawl_ratio": None,
        "total_clicks": 0,
        "total_impressions": 0,
    }


def top_queries(
    session_id: str,
    *,
    sort: str = "clicks",
    limit: int = 100,
) -> list[dict[str, Any]]:
    if not db_exists(session_id):
        return []
    if sort not in ("clicks", "impressions"):
        sort = "clicks"
    return query_dict(
        session_id,
        f"""
        SELECT
            query,
            SUM(clicks) AS clicks,
            SUM(impressions) AS impressions,
            ROUND(AVG(position), 1) AS position,
            ROUND(AVG(ctr), 4) AS ctr
        FROM gsc_queries
        GROUP BY query
        ORDER BY {sort} DESC
        LIMIT ?
        """,  # noqa: S608
        (int(limit),),
    )
