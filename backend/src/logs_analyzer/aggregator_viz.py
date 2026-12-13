"""Phase 5 — Aggregations pour endpoints de visualisations Botify-grade.

Vit a cote de :mod:`aggregator` et :mod:`aggregator_ai` pour ne pas
alourdir le module principal. Tous les KPI lus sont sur log_hits +
sitemap_urls + page enrichments deja peuples.
"""

from __future__ import annotations

from typing import Any, Literal

from logs_analyzer.storage import db_exists, query, query_dict

# ---------------------------------------------------------------------------
# F5B-1 — crawl-by-bot-timeline
# ---------------------------------------------------------------------------

# Couleurs suggeres pour les familles bien connues. Les inconnues retombent
# sur None (le frontend gere une palette fallback).
_BOT_COLOR_HINTS: dict[str, str] = {
    "googlebot": "#10B981",
    "bingbot": "#06B6D4",
    "yandexbot": "#EF4444",
    "baiduspider": "#F59E0B",
    "ahrefsbot": "#8B5CF6",
    "semrushbot": "#EC4899",
    "gptbot": "#3B82F6",
    "claudebot": "#F59E0B",
    "perplexitybot": "#06B6D4",
    "ccbot": "#A3A3A3",
    "bytespider": "#EA580C",
    "applebot": "#94A3B8",
}


def crawl_by_bot_timeline(
    session_id: str,
    *,
    bot_families: list[str] | None = None,
    granularity: Literal["day", "hour"] = "day",
) -> dict[str, Any]:
    """Timeline par famille de bot. Si `bot_families` est None, prend le
    top 10 par total hits.

    Output : ``{bot_families: [{family, color_hint, points: [{day, hits}]}]}``.
    `day` est ``YYYY-MM-DD`` (granularity=day) ou ``YYYY-MM-DDTHH:00`` (hour).
    """
    if not db_exists(session_id):
        return {"bot_families": []}
    if granularity not in ("day", "hour"):
        granularity = "day"

    if not bot_families:
        # Top 10 par total hits
        top_rows = query(
            session_id,
            """
            SELECT bot_family, COUNT(*) AS hits
            FROM log_hits
            WHERE bot_family IS NOT NULL AND bot_family <> ''
            GROUP BY bot_family
            ORDER BY hits DESC
            LIMIT 10
            """,
        )
        families = [r[0] for r in top_rows]
    else:
        families = list(dict.fromkeys(bot_families))[:20]

    if not families:
        return {"bot_families": []}

    ts_expr = (
        "date::VARCHAR"
        if granularity == "day"
        else "strftime(date_trunc('hour', ts), '%Y-%m-%dT%H:00')"
    )
    placeholders = ",".join(["?"] * len(families))
    rows = query(
        session_id,
        f"""
        SELECT bot_family, {ts_expr} AS bucket_ts, COUNT(*) AS hits
        FROM log_hits
        WHERE bot_family IN ({placeholders})
        GROUP BY bot_family, bucket_ts
        ORDER BY bot_family, bucket_ts
        """,  # noqa: S608 — ts_expr et placeholders construits depuis whitelist
        tuple(families),
    )
    series_by_family: dict[str, list[dict[str, Any]]] = {f: [] for f in families}
    for fam, bucket_ts, hits in rows:
        series_by_family.setdefault(fam, []).append({"day": bucket_ts, "hits": int(hits)})

    out_families = [
        {
            "family": f,
            "color_hint": _BOT_COLOR_HINTS.get(f),
            "points": series_by_family.get(f, []),
        }
        for f in families
    ]
    return {"bot_families": out_families}


# ---------------------------------------------------------------------------
# F5B-2 — discovery-funnel
# ---------------------------------------------------------------------------


def discovery_funnel(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
    sitemap_filters_clause: str = "",
    sitemap_filters_params: list[Any] | None = None,
) -> dict[str, Any]:
    """5-stage SEO funnel.

    Stages :
      1. in_sitemap (count from sitemap_urls)
      2. crawled_by_googlebot (DISTINCT url_path WHERE bot_family='googlebot')
      3. indexable (page_indexable=true)
      4. responded_2xx
      5. active_seo (referer SEO existe pour cette URL)
    """
    if not db_exists(session_id):
        return {
            "stages": [],
            "sitemap_present": False,
            "enrich_done": False,
        }

    # Stage 1 : sitemap
    sitemap_where = f"WHERE {sitemap_filters_clause}" if sitemap_filters_clause else ""
    sm_row = query(
        session_id,
        f"SELECT COUNT(*) FROM sitemap_urls {sitemap_where}",  # noqa: S608
        tuple(sitemap_filters_params or []),
    )
    sitemap_count = int(sm_row[0][0]) if sm_row else 0
    sitemap_present = sitemap_count > 0
    extra_where = f" AND {filters_clause}" if filters_clause else ""
    scoped_params = (bot_family, *(filters_params or []))

    # Stage 2 : crawled_by_googlebot
    cr_row = query(
        session_id,
        f"""
        SELECT COUNT(DISTINCT url_path)
        FROM log_hits
        WHERE bot_family = ?
        {extra_where}
        """,  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        scoped_params,
    )
    crawled_count = int(cr_row[0][0]) if cr_row else 0

    # Stage 3 : indexable (parmi les URLs crawlees Googlebot)
    idx_row = query(
        session_id,
        f"""
        SELECT COUNT(DISTINCT url_path)
        FROM log_hits
        WHERE bot_family = ? AND page_indexable = TRUE
        {extra_where}
        """,  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        scoped_params,
    )
    indexable_count = int(idx_row[0][0]) if idx_row else 0

    # enrich_done : au moins une URL Googlebot a un page_indexable non-null
    enr_row = query(
        session_id,
        f"""
        SELECT COUNT(*) FROM log_hits
        WHERE bot_family = ? AND page_indexable IS NOT NULL
        {extra_where}
        LIMIT 1
        """,  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        scoped_params,
    )
    enrich_done = bool(enr_row and int(enr_row[0][0]) > 0)

    # Stage 4 : 2xx (parmi les URLs Googlebot)
    ok_row = query(
        session_id,
        f"""
        SELECT COUNT(DISTINCT url_path)
        FROM log_hits
        WHERE bot_family = ? AND status BETWEEN 200 AND 299
        {extra_where}
        """,  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        scoped_params,
    )
    ok_count = int(ok_row[0][0]) if ok_row else 0

    # Stage 5 : active SEO referer
    seo_patterns = (
        r"^https?://(www\.)?google\.[a-z.]+/",
        r"bing\.com/search",
        r"duckduckgo\.com",
        r"^https?://(www\.)?yahoo\.[a-z.]+/search",
        r"^https?://(www\.)?yandex\.[a-z.]+/",
        r"^https?://(www\.)?baidu\.com",
    )
    pieces = " OR ".join(["regexp_matches(referer, ?)"] * len(seo_patterns))
    active_row = query(
        session_id,
        f"""
        WITH scoped_urls AS (
            SELECT DISTINCT url_path
            FROM log_hits
            WHERE bot_family = ?
            {extra_where}
        )
        SELECT COUNT(DISTINCT url_path)
        FROM log_hits l
        WHERE l.referer IS NOT NULL AND l.referer <> ''
          AND ({pieces})
          AND EXISTS (SELECT 1 FROM scoped_urls s WHERE s.url_path = l.url_path)
        """,  # noqa: S608 — pieces construit depuis whitelist
        (*scoped_params, *seo_patterns),
    )
    active_count = int(active_row[0][0]) if active_row else 0

    raw = [
        ("in_sitemap", sitemap_count),
        ("crawled_by_googlebot", crawled_count),
        ("indexable", indexable_count),
        ("responded_2xx", ok_count),
        ("active_seo", active_count),
    ]
    stages: list[dict[str, Any]] = []
    prev: int | None = None
    for name, count in raw:
        dropoff: float | None = None
        if prev is not None and prev > 0:
            dropoff = round((1.0 - count / prev) * 100, 2)
        stages.append({"name": name, "count": count, "dropoff_pct_from_previous": dropoff})
        prev = count

    return {
        "stages": stages,
        "sitemap_present": sitemap_present,
        "enrich_done": enrich_done,
    }


# ---------------------------------------------------------------------------
# F5B-3 — crawl-ratio-by-template
# ---------------------------------------------------------------------------


def crawl_ratio_by_template(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
) -> dict[str, Any]:
    """Pour chaque template : urls connus (enrich) vs crawles Googlebot."""
    if not db_exists(session_id):
        return {"rows": [], "enrich_done": False}

    extra_where = f" AND {filters_clause}" if filters_clause else ""
    enr_row = query(
        session_id,
        f"""
        SELECT COUNT(*)
        FROM log_hits
        WHERE page_template IS NOT NULL
        {extra_where}
        LIMIT 1
        """,  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        tuple(filters_params or []),
    )
    enrich_done = bool(enr_row and int(enr_row[0][0]) > 0)
    if not enrich_done:
        return {"rows": [], "enrich_done": False}

    rows = query_dict(
        session_id,
        f"""
        WITH per_template AS (
            SELECT
                page_template AS template,
                COUNT(DISTINCT url_path) AS total_urls_known
            FROM log_hits
            WHERE page_template IS NOT NULL
              {extra_where}
            GROUP BY page_template
        ),
        per_template_gb AS (
            SELECT
                page_template AS template,
                COUNT(DISTINCT url_path) AS urls_crawled,
                COUNT(*) AS hits_googlebot
            FROM log_hits
            WHERE page_template IS NOT NULL
              AND bot_family = ?
              {extra_where}
            GROUP BY page_template
        )
        SELECT
            t.template,
            t.total_urls_known,
            COALESCE(g.urls_crawled, 0) AS urls_crawled,
            COALESCE(g.hits_googlebot, 0) AS hits_googlebot
        FROM per_template t
        LEFT JOIN per_template_gb g ON g.template = t.template
        ORDER BY (CAST(COALESCE(g.urls_crawled, 0) AS DOUBLE)
                  / NULLIF(t.total_urls_known, 0)) ASC NULLS FIRST
        """,  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        (*(filters_params or []), bot_family, *(filters_params or [])),
    )
    out: list[dict[str, Any]] = []
    for r in rows:
        total = int(r["total_urls_known"] or 0)
        crawled = int(r["urls_crawled"] or 0)
        ratio = round(crawled / total, 4) if total else 0.0
        out.append(
            {
                "template": r["template"],
                "total_urls_known": total,
                "urls_crawled": crawled,
                "ratio_crawled": ratio,
                "hits_googlebot": int(r["hits_googlebot"] or 0),
            }
        )
    return {"rows": out, "enrich_done": True}


# ---------------------------------------------------------------------------
# F5B-4 — days-since-crawl-histogram
# ---------------------------------------------------------------------------


def days_since_crawl_histogram(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
) -> dict[str, Any]:
    """Histogramme de "days since last bot hit" bucketise.

    Buckets : [0, 1-7, 8-30, 31-60, 61-130, >130]. Le >130 a danger=True.
    """
    if not db_exists(session_id):
        return {"buckets": []}

    extra_where = f" AND {filters_clause}" if filters_clause else ""
    rows = query(
        session_id,
        f"""
        WITH per_url AS (
            SELECT url_path, MAX(ts) AS last_seen
            FROM log_hits
            WHERE bot_family = ?
            {extra_where}
            GROUP BY url_path
        ),
        with_silent AS (
            SELECT
                url_path,
                DATE_DIFF('day', last_seen, (SELECT MAX(ts) FROM log_hits)) AS days_silent
            FROM per_url
        )
        SELECT
            SUM(CASE WHEN days_silent = 0 THEN 1 ELSE 0 END) AS b0,
            SUM(CASE WHEN days_silent BETWEEN 1 AND 7 THEN 1 ELSE 0 END) AS b1_7,
            SUM(CASE WHEN days_silent BETWEEN 8 AND 30 THEN 1 ELSE 0 END) AS b8_30,
            SUM(CASE WHEN days_silent BETWEEN 31 AND 60 THEN 1 ELSE 0 END) AS b31_60,
            SUM(CASE WHEN days_silent BETWEEN 61 AND 130 THEN 1 ELSE 0 END) AS b61_130,
            SUM(CASE WHEN days_silent > 130 THEN 1 ELSE 0 END) AS bgt130
        FROM with_silent
        """,  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        (bot_family, *(filters_params or [])),
    )
    if not rows:
        return {"buckets": []}
    b0, b1, b8, b31, b61, bgt = rows[0]
    buckets = [
        {"label": "0", "count": int(b0 or 0), "danger": False},
        {"label": "1-7", "count": int(b1 or 0), "danger": False},
        {"label": "8-30", "count": int(b8 or 0), "danger": False},
        {"label": "31-60", "count": int(b31 or 0), "danger": False},
        {"label": "61-130", "count": int(b61 or 0), "danger": False},
        {"label": ">130", "count": int(bgt or 0), "danger": True},
    ]
    return {"buckets": buckets}


# ---------------------------------------------------------------------------
# F5B-5 — mobile-desktop-by-template
# ---------------------------------------------------------------------------


def mobile_desktop_by_template(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
) -> dict[str, Any]:
    """Split Googlebot Smartphone vs Desktop hits par template."""
    if not db_exists(session_id):
        return {"templates": [], "enrich_done": False}

    extra_where = f" AND {filters_clause}" if filters_clause else ""
    enr_row = query(
        session_id,
        f"""
        SELECT COUNT(*)
        FROM log_hits
        WHERE page_template IS NOT NULL
        {extra_where}
        LIMIT 1
        """,  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        tuple(filters_params or []),
    )
    enrich_done = bool(enr_row and int(enr_row[0][0]) > 0)
    if not enrich_done:
        return {"templates": [], "enrich_done": False}

    rows = query_dict(
        session_id,
        f"""
        SELECT
            page_template AS template,
            SUM(CASE WHEN bot_subtype = 'smartphone' THEN 1 ELSE 0 END) AS mobile_hits,
            SUM(CASE WHEN bot_subtype = 'desktop' THEN 1 ELSE 0 END) AS desktop_hits
        FROM log_hits
        WHERE bot_family = ?
          AND page_template IS NOT NULL
          {extra_where}
        GROUP BY page_template
        ORDER BY (
            SUM(CASE WHEN bot_subtype = 'smartphone' THEN 1 ELSE 0 END)
            + SUM(CASE WHEN bot_subtype = 'desktop' THEN 1 ELSE 0 END)
        ) DESC
        """,  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        (bot_family, *(filters_params or [])),
    )
    out: list[dict[str, Any]] = []
    for r in rows:
        m = int(r["mobile_hits"] or 0)
        d = int(r["desktop_hits"] or 0)
        total = m + d
        if total == 0:
            mp = dp = 0.0
        else:
            mp = round(m / total * 100, 1)
            dp = round(d / total * 100, 1)
        out.append(
            {
                "template": r["template"],
                "mobile_hits": m,
                "desktop_hits": d,
                "total": total,
                "mobile_pct": mp,
                "desktop_pct": dp,
                "warning": mp < 50.0 and total > 0,
            }
        )
    return {"templates": out, "enrich_done": True}


# ---------------------------------------------------------------------------
# F5B-6 — bot-by-template-heatmap
# ---------------------------------------------------------------------------


def bot_by_template_heatmap(
    session_id: str,
    *,
    max_bots: int = 12,
    max_templates: int = 20,
) -> dict[str, Any]:
    """Matrix (bot family) x (template) avec top-N par total hits."""
    if not db_exists(session_id):
        return {"rows": [], "cols": [], "cells": [], "enrich_done": False}

    enr_row = query(
        session_id,
        "SELECT COUNT(*) FROM log_hits WHERE page_template IS NOT NULL LIMIT 1",
    )
    enrich_done = bool(enr_row and int(enr_row[0][0]) > 0)
    if not enrich_done:
        return {"rows": [], "cols": [], "cells": [], "enrich_done": False}

    bots_rows = query(
        session_id,
        """
        SELECT bot_family, COUNT(*) AS hits
        FROM log_hits
        WHERE page_template IS NOT NULL
          AND bot_family IS NOT NULL AND bot_family <> ''
        GROUP BY bot_family
        ORDER BY hits DESC
        LIMIT ?
        """,
        (max_bots,),
    )
    bots = [r[0] for r in bots_rows]

    tpl_rows = query(
        session_id,
        """
        SELECT page_template, COUNT(*) AS hits
        FROM log_hits
        WHERE page_template IS NOT NULL
        GROUP BY page_template
        ORDER BY hits DESC
        LIMIT ?
        """,
        (max_templates,),
    )
    templates = [r[0] for r in tpl_rows]

    if not bots or not templates:
        return {
            "rows": [{"bot_family": b} for b in bots],
            "cols": [{"template": t} for t in templates],
            "cells": [],
            "enrich_done": True,
        }

    bot_idx = {b: i for i, b in enumerate(bots)}
    tpl_idx = {t: j for j, t in enumerate(templates)}
    bot_ph = ",".join(["?"] * len(bots))
    tpl_ph = ",".join(["?"] * len(templates))
    cell_rows = query(
        session_id,
        f"""
        SELECT bot_family, page_template, COUNT(*) AS hits
        FROM log_hits
        WHERE bot_family IN ({bot_ph})
          AND page_template IN ({tpl_ph})
        GROUP BY bot_family, page_template
        """,  # noqa: S608 — placeholders whitelisted
        (*bots, *templates),
    )
    cells = [
        {
            "row_idx": bot_idx[bf],
            "col_idx": tpl_idx[tpl],
            "hits": int(hits),
        }
        for bf, tpl, hits in cell_rows
    ]
    return {
        "rows": [{"bot_family": b} for b in bots],
        "cols": [{"template": t} for t in templates],
        "cells": cells,
        "enrich_done": True,
    }


# ---------------------------------------------------------------------------
# F5B-7 — status-code-matrix
# ---------------------------------------------------------------------------

# Codes specifiques attendus en sortie. Les autres codes sont sommes dans
# le bucket de classe (2xx/3xx/4xx/5xx).
_STATUS_SPECIFIC_CODES: tuple[int, ...] = (200, 301, 302, 304, 404, 410, 500, 502, 503)


def status_code_matrix(
    session_id: str,
    *,
    bot_family: str | None = None,
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
) -> dict[str, Any]:
    """Matrix (day) x (code class + codes specifiques)."""
    if not db_exists(session_id):
        return {"days": [], "codes": [], "cells": []}

    where_parts: list[str] = []
    params: list[Any] = []
    if bot_family is not None:
        where_parts.append("bot_family = ?")
        params.append(bot_family)
    if filters_clause:
        where_parts.append(filters_clause)
        params.extend(filters_params or [])
    where = f"WHERE {' AND '.join(where_parts)}" if where_parts else ""

    rows = query(
        session_id,
        f"""
        SELECT date::VARCHAR AS day, status, COUNT(*) AS n
        FROM log_hits
        {where}
        GROUP BY day, status
        ORDER BY day, status
        """,  # noqa: S608 — where figé
        tuple(params),
    )
    if not rows:
        return {"days": [], "codes": [], "cells": []}

    code_classes = ["2xx", "3xx", "4xx", "5xx"]
    specific_codes_str = [str(c) for c in _STATUS_SPECIFIC_CODES]
    out_codes = code_classes + specific_codes_str

    days_set: set[str] = set()
    aggregated: dict[tuple[str, str], int] = {}
    for day, status, n in rows:
        days_set.add(day)
        # Classe
        if 200 <= status < 300:
            cls = "2xx"
        elif 300 <= status < 400:
            cls = "3xx"
        elif 400 <= status < 500:
            cls = "4xx"
        else:
            cls = "5xx"
        aggregated[(day, cls)] = aggregated.get((day, cls), 0) + int(n)
        if status in _STATUS_SPECIFIC_CODES:
            key = (day, str(status))
            aggregated[key] = aggregated.get(key, 0) + int(n)

    days_sorted = sorted(days_set)
    cells = [{"day": d, "code": c, "count": int(v)} for (d, c), v in aggregated.items() if v > 0]
    cells.sort(key=lambda x: (x["day"], x["code"]))
    return {"days": days_sorted, "codes": out_codes, "cells": cells}


# ---------------------------------------------------------------------------
# F5B-8 — health-scores
# ---------------------------------------------------------------------------


def page_health_scores(
    session_id: str,
    *,
    limit: int = 100,
    offset: int = 0,
    sort_dir: str = "desc",
    cap: int = 10000,
) -> dict[str, Any]:
    """Calcule un score 0-100 par URL.

    25 pts crawled_recently (Googlebot hit ≤ 30j) + 20 pts no_errors +
    15 pts indexable + 20 pts has_active_seo + 20 pts in_sitemap.

    Si la table sitemap_urls est vide, on award les 20 pts in_sitemap
    automatiquement (don't penalize). On documente ca dans le schema.
    """
    if not db_exists(session_id):
        return {"items": [], "total": 0, "sitemap_present": False}

    sm_row = query(session_id, "SELECT COUNT(*) FROM sitemap_urls")
    sitemap_present = bool(sm_row and int(sm_row[0][0]) > 0)

    seo_patterns = (
        r"^https?://(www\.)?google\.[a-z.]+/",
        r"bing\.com/search",
        r"duckduckgo\.com",
        r"^https?://(www\.)?yahoo\.[a-z.]+/search",
        r"^https?://(www\.)?yandex\.[a-z.]+/",
        r"^https?://(www\.)?baidu\.com",
    )
    seo_pieces = " OR ".join(["regexp_matches(referer, ?)"] * len(seo_patterns))

    direction = "ASC" if sort_dir.lower() == "asc" else "DESC"
    # Score calcule en SQL via CASE WHEN. last_status_2xx : on prend
    # ANY_VALUE du status pour la derniere date max.
    if sitemap_present:
        sitemap_clause = "(EXISTS (SELECT 1 FROM sitemap_urls s WHERE s.url_path = u.url_path))"
    else:
        # award automatique
        sitemap_clause = "TRUE"

    sql = f"""
        WITH cap_set AS (
            SELECT DISTINCT url_path
            FROM log_hits
            ORDER BY url_path
            LIMIT ?
        ),
        per_url AS (
            SELECT
                u.url_path,
                MAX(CASE WHEN h.bot_family = 'googlebot' THEN h.ts END) AS gb_last_seen,
                ANY_VALUE(h.page_template) AS template,
                BOOL_OR(h.page_indexable = TRUE) AS indexable_any,
                MAX(CASE WHEN h.bot_family = 'googlebot' THEN h.ts END)
                    AS gb_max_ts,
                BOOL_OR(
                    h.bot_family = 'googlebot'
                    AND h.status BETWEEN 200 AND 299
                ) AS gb_2xx_any,
                BOOL_OR(
                    h.referer IS NOT NULL AND h.referer <> ''
                    AND ({seo_pieces})
                ) AS seo_any,
                MAX(h.ts)::VARCHAR AS last_seen_str
            FROM cap_set u
            JOIN log_hits h ON h.url_path = u.url_path
            GROUP BY u.url_path
        ),
        scored AS (
            SELECT
                u.url_path,
                u.template,
                u.last_seen_str,
                CASE
                    WHEN u.gb_last_seen IS NOT NULL
                     AND DATE_DIFF('day', u.gb_last_seen, (SELECT MAX(ts) FROM log_hits)) <= 30
                    THEN 25 ELSE 0
                END AS s_crawled_recently,
                CASE WHEN u.gb_2xx_any THEN 20 ELSE 0 END AS s_no_errors,
                CASE WHEN u.indexable_any THEN 15 ELSE 0 END AS s_indexable,
                CASE WHEN u.seo_any THEN 20 ELSE 0 END AS s_has_active_seo,
                CASE WHEN {sitemap_clause} THEN 20 ELSE 0 END AS s_in_sitemap
            FROM per_url u
        )
        SELECT
            url_path, template, last_seen_str,
            s_crawled_recently, s_no_errors, s_indexable,
            s_has_active_seo, s_in_sitemap,
            (s_crawled_recently + s_no_errors + s_indexable
                + s_has_active_seo + s_in_sitemap) AS score
        FROM scored
        ORDER BY score {direction}, url_path ASC
        LIMIT ? OFFSET ?
    """  # noqa: S608 — direction et sitemap_clause whitelistes
    rows = query_dict(session_id, sql, (cap, *seo_patterns, limit, offset))

    total_row = query(session_id, "SELECT COUNT(DISTINCT url_path) FROM log_hits")
    total = int(total_row[0][0]) if total_row else 0
    if total > cap:
        total = cap

    items: list[dict[str, Any]] = []
    for r in rows:
        reasons: list[str] = []
        if int(r.get("s_crawled_recently") or 0) > 0:
            reasons.append("crawled_recently")
        if int(r.get("s_no_errors") or 0) > 0:
            reasons.append("no_errors")
        if int(r.get("s_indexable") or 0) > 0:
            reasons.append("indexable")
        if int(r.get("s_has_active_seo") or 0) > 0:
            reasons.append("has_active_seo")
        if int(r.get("s_in_sitemap") or 0) > 0:
            reasons.append("in_sitemap" if sitemap_present else "in_sitemap_assumed")
        items.append(
            {
                "url_path": r["url_path"],
                "score": int(r["score"] or 0),
                "reasons": reasons,
                "template": r.get("template"),
                "last_seen": r.get("last_seen_str"),
            }
        )
    return {"items": items, "total": total, "sitemap_present": sitemap_present}
