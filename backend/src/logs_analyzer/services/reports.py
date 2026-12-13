"""Génération de rapports Markdown pour une session (Phase G).

Construit un audit complet text-only consommable par :
- copier-coller dans un email/notion/slack
- conversion en PDF via un outil externe (pandoc, mdpdf, etc.)
- archive client en lecture humaine

Sections (toujours présentes, vides si pas de données) :
1. Vue d'ensemble (stats summary)
2. Bots
3. Status codes
4. Crawl waste (Googlebot)
5. Top URLs Googlebot
6. Sitemap coverage
7. Crawl × logs (si import CrawlObserver présent)
8. GSC (si import présent)
9. Insights

Aucune dépendance lourde (pas de jinja). Le code reste lisible et testable.
"""

from __future__ import annotations

from typing import Any

from logs_analyzer import aggregator, aggregator_crawl, aggregator_gsc, metadata
from logs_analyzer.storage import db_exists, query_dict


def _kv_table(rows: list[tuple[str, Any]]) -> str:
    if not rows:
        return "_(aucune donnée)_\n"
    out = ["| Métrique | Valeur |", "|---|---|"]
    for k, v in rows:
        out.append(f"| {k} | {v} |")
    return "\n".join(out) + "\n"


def _table(headers: list[str], rows: list[list[Any]]) -> str:
    if not rows:
        return "_(aucune ligne)_\n"
    out = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        out.append("| " + " | ".join(str(v) if v is not None else "—" for v in row) + " |")
    return "\n".join(out) + "\n"


def _format_pct(value: Any) -> str:
    if value is None:
        return "—"
    try:
        return f"{float(value) * 100:.2f} %" if float(value) <= 1.0 else f"{float(value):.2f} %"
    except (TypeError, ValueError):
        return str(value)


# ---------------------------------------------------------------------------
# Sections
# ---------------------------------------------------------------------------


def _filter_suffix(filters_clause: str) -> str:
    return f" AND {filters_clause}" if filters_clause else ""


def _where_suffix(filters_clause: str) -> str:
    return f" WHERE {filters_clause}" if filters_clause else ""


def _section_overview(
    session_id: str,
    *,
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
) -> str:
    sess = metadata.get_session(session_id)
    summary = (
        aggregator.segment_summary(
            session_id,
            where_clause=filters_clause,
            where_params=filters_params or [],
        )
        if filters_clause
        else aggregator.stats_summary(session_id) or {}
    )
    rows: list[tuple[str, Any]] = []
    if sess is not None:
        rows.extend(
            [
                ("Session", sess.label),
                ("Site", sess.site_url),
                ("Statut", sess.status),
                ("Hits totaux", sess.total_hits or 0),
                ("Hits Googlebot", sess.googlebot_hits or 0),
                ("Hits IA bots", sess.ai_bot_hits or 0),
                ("Hits spoofés", sess.spoofed_hits or 0),
            ]
        )
    rows.extend(
        [
            ("URLs uniques", summary.get("unique_urls", 0)),
            ("IPs uniques", summary.get("unique_ips", 0)),
            ("Fenêtre début", summary.get("window_start") or "—"),
            ("Fenêtre fin", summary.get("window_end") or "—"),
            ("Jours observés", summary.get("window_days") or 0),
        ]
    )
    return "## Vue d'ensemble\n\n" + _kv_table(rows) + "\n"


def _section_bots(
    session_id: str,
    *,
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
) -> str:
    rows = (
        aggregator.hits_by_bot_family(
            session_id,
            filters_clause=filters_clause,
            filters_params=filters_params or [],
        )
        or []
    )
    table = _table(
        ["Bot", "Hits", "Verified", "Spoofed", "TTFB moy. (ms)"],
        [
            [
                r.get("bot_family"),
                r.get("hits"),
                r.get("verified"),
                r.get("spoofed"),
                r.get("avg_response_ms"),
            ]
            for r in rows
        ],
    )
    return "## Bots\n\n" + table + "\n"


def _section_status(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
) -> str:
    if not db_exists(session_id):
        return "## Status codes\n\n_(aucune donnée)_\n\n"
    extra_where = _filter_suffix(filters_clause)
    rows = query_dict(
        session_id,
        f"""
        SELECT
            CASE
                WHEN status BETWEEN 200 AND 299 THEN '2xx'
                WHEN status BETWEEN 300 AND 399 THEN '3xx'
                WHEN status BETWEEN 400 AND 499 THEN '4xx'
                WHEN status BETWEEN 500 AND 599 THEN '5xx'
                ELSE 'other'
            END AS bucket,
            COUNT(*) AS hits
        FROM log_hits
        WHERE bot_family = ?
        {extra_where}
        GROUP BY bucket
        ORDER BY bucket
        """,  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        (bot_family, *(filters_params or [])),
    )
    table = _table(
        ["Bucket", "Hits Googlebot"],
        [[r["bucket"], r["hits"]] for r in rows],
    )
    return "## Status codes Googlebot\n\n" + table + "\n"


def _section_waste(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
) -> str:
    try:
        data = aggregator.crawl_waste_breakdown(
            session_id,
            bot_family=bot_family,
            filters_clause=filters_clause,
            filters_params=filters_params or [],
        )
    except Exception:
        return "## Waste crawl Googlebot\n\n_(non disponible)_\n\n"
    if not data:
        return "## Waste crawl Googlebot\n\n_(aucune donnée)_\n\n"
    rows: list[tuple[str, Any]] = [
        ("Total hits Googlebot", data.get("total", 0)),
        ("4xx", f"{data.get('hits_4xx', 0)} ({_format_pct(data.get('pct_4xx'))})"),
        ("5xx", f"{data.get('hits_5xx', 0)} ({_format_pct(data.get('pct_5xx'))})"),
        ("3xx", f"{data.get('hits_3xx', 0)} ({_format_pct(data.get('pct_3xx'))})"),
        (
            "noindex",
            f"{data.get('hits_noindex', 0)} ({_format_pct(data.get('pct_noindex'))})",
        ),
        (
            "URLs paramétrées",
            f"{data.get('hits_with_params', 0)} ({_format_pct(data.get('pct_with_params'))})",
        ),
        (
            "Static (CSS/JS/images)",
            f"{data.get('hits_static', 0)} ({_format_pct(data.get('pct_static'))})",
        ),
        ("Waste total", _format_pct(data.get("waste_pct"))),
    ]
    return "## Waste crawl Googlebot\n\n" + _kv_table(rows) + "\n"


def _section_top_urls(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
) -> str:
    if not db_exists(session_id):
        return "## Top URLs Googlebot\n\n_(aucune donnée)_\n\n"
    extra_where = _filter_suffix(filters_clause)
    rows = query_dict(
        session_id,
        f"""
        SELECT url_path, COUNT(*) AS hits
        FROM log_hits
        WHERE bot_family = ?
        {extra_where}
        GROUP BY url_path
        ORDER BY hits DESC
        LIMIT 20
        """,  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        (bot_family, *(filters_params or [])),
    )
    table = _table(
        ["URL", "Hits"],
        [[r["url_path"], r["hits"]] for r in rows],
    )
    return "## Top URLs Googlebot (top 20)\n\n" + table + "\n"


def _section_sitemap(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
    sitemap_filters_clause: str = "",
    sitemap_filters_params: list[Any] | None = None,
) -> str:
    if not db_exists(session_id):
        return "## Sitemap coverage\n\n_(aucune donnée)_\n\n"
    try:
        sitemap_where = _where_suffix(sitemap_filters_clause)
        logs_extra = _filter_suffix(filters_clause)
        rows = query_dict(
            session_id,
            f"""
            WITH sm AS (SELECT DISTINCT url_full_hash FROM sitemap_urls{sitemap_where}),
                 logs AS (
                    SELECT DISTINCT url_full_hash FROM log_hits
                    WHERE bot_family = ?
                    {logs_extra}
                 )
            SELECT
                (SELECT COUNT(*) FROM sm) AS sitemap_urls,
                (SELECT COUNT(*) FROM sm s JOIN logs l USING (url_full_hash)) AS in_both,
                (SELECT COUNT(*) FROM sm s
                 WHERE NOT EXISTS (SELECT 1 FROM logs l WHERE l.url_full_hash = s.url_full_hash)
                ) AS sitemap_only,
                (SELECT COUNT(*) FROM logs l
                 WHERE NOT EXISTS (SELECT 1 FROM sm s WHERE s.url_full_hash = l.url_full_hash)
                ) AS logs_only
            """,  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
            (
                *(sitemap_filters_params or []),
                bot_family,
                *(filters_params or []),
            ),
        )
    except Exception:
        return "## Sitemap coverage\n\n_(non disponible)_\n\n"
    if not rows:
        return "## Sitemap coverage\n\n_(aucune donnée)_\n\n"
    r = rows[0]
    return (
        "## Sitemap coverage\n\n"
        + _kv_table(
            [
                ("URLs sitemap", r.get("sitemap_urls", 0)),
                ("Sitemap ∩ Logs Googlebot", r.get("in_both", 0)),
                ("Sitemap seul (non vues)", r.get("sitemap_only", 0)),
                ("Logs seul (orphans)", r.get("logs_only", 0)),
            ]
        )
        + "\n"
    )


def _section_crawl(session_id: str) -> str:
    if not db_exists(session_id):
        return ""
    summary = aggregator_crawl.crawl_import_summary(session_id)
    if not summary:
        return ""
    coverage = aggregator_crawl.crawl_logs_coverage(session_id) or {}
    indexability = aggregator_crawl.indexability_waste(session_id, limit=10) or []
    return (
        "## Crawl × Logs (CrawlObserver)\n\n"
        + _kv_table(
            [
                ("Pages crawlées", summary.get("pages_count", 0)),
                ("Liens", summary.get("links_count", 0)),
                ("Sitemaps URLs importées", summary.get("sitemap_urls_count", 0)),
                ("Importé le", summary.get("imported_at") or "—"),
            ]
        )
        + "\n### Couverture\n\n"
        + _kv_table(
            [
                ("Logs ∩ Crawl", coverage.get("in_both", 0)),
                ("Logs only", coverage.get("in_logs_only", 0)),
                ("Crawl only", coverage.get("in_crawl_only", 0)),
                ("Sitemap", coverage.get("in_sitemap", 0)),
            ]
        )
        + "\n### Top pages non-indexables consommant du budget Googlebot\n\n"
        + _table(
            ["URL", "Status crawl", "Raison", "Hits"],
            [
                [
                    r.get("url"),
                    r.get("crawl_status"),
                    r.get("index_reason"),
                    r.get("hits"),
                ]
                for r in indexability
            ],
        )
        + "\n"
    )


def _section_gsc(session_id: str) -> str:
    if not db_exists(session_id):
        return ""
    overlap = aggregator_gsc.gsc_overlap(session_id) or {}
    if (overlap.get("gsc_total") or 0) == 0:
        return ""
    no_crawl = aggregator_gsc.pages_with_impressions_no_crawl(session_id, limit=10) or []
    return (
        "## GSC (Search Console)\n\n"
        + _kv_table(
            [
                ("URLs en GSC", overlap.get("gsc_total", 0)),
                ("GSC ∩ Logs Googlebot", overlap.get("gsc_and_logs", 0)),
                ("GSC ∩ Crawl", overlap.get("gsc_and_crawl", 0)),
                ("GSC seul", overlap.get("gsc_only", 0)),
            ]
        )
        + "\n### Top opportunités (impressions GSC sans crawl bot)\n\n"
        + _table(
            ["URL", "Impressions", "Clics", "Position"],
            [
                [
                    r.get("page_url"),
                    r.get("impressions"),
                    r.get("clicks"),
                    r.get("position"),
                ]
                for r in no_crawl
            ],
        )
        + "\n"
    )


def _section_insights(session_id: str) -> str:
    """Liste les insights stockés en metadata pour cette session."""
    try:
        from logs_analyzer.insights import engine as insights_engine

        items = insights_engine.list_insights(session_id) or []
    except Exception:
        return ""
    if not items:
        return ""
    table = _table(
        ["Sévérité", "Pattern", "Titre", "Action"],
        [
            [
                i.get("severity"),
                i.get("pattern"),
                i.get("title"),
                (i.get("recommendation") or "")[:80],
            ]
            for i in items[:30]
        ],
    )
    return "## Insights détectés\n\n" + table + "\n"


# ---------------------------------------------------------------------------
# Public entry
# ---------------------------------------------------------------------------


def render_markdown_report(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
    sitemap_filters_clause: str = "",
    sitemap_filters_params: list[Any] | None = None,
    segment_label: str | None = None,
) -> str:
    """Construit le rapport complet en Markdown."""
    sess = metadata.get_session(session_id)
    title = f"# Audit logs SEO — {sess.label if sess else session_id}\n\n"
    if sess is not None:
        title += f"**Site** : {sess.site_url}\n\n"
    if segment_label:
        title += f"**Segment** : {segment_label}\n\n"
    common: dict[str, Any] = {
        "filters_clause": filters_clause,
        "filters_params": filters_params or [],
    }
    sections = [
        title,
        _section_overview(session_id, **common),
        _section_bots(session_id, **common),
        _section_status(session_id, bot_family=bot_family, **common),
        _section_waste(session_id, bot_family=bot_family, **common),
        _section_top_urls(session_id, bot_family=bot_family, **common),
        _section_sitemap(
            session_id,
            bot_family=bot_family,
            sitemap_filters_clause=sitemap_filters_clause,
            sitemap_filters_params=sitemap_filters_params or [],
            **common,
        ),
        _section_crawl(session_id),
        _section_gsc(session_id),
        _section_insights(session_id),
    ]
    return "\n".join(s for s in sections if s)
