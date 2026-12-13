"""Phase 6.6 — rapport de session imprimable (HTML → PDF).

Génère un document HTML **autonome** (CSS inline, ``@media print``) qui
reprend la synthèse exécutive d'une session : KPIs, bots, gaspillage,
status codes Googlebot, top URLs, complétude. Pensé pour « Imprimer →
Enregistrer en PDF » côté navigateur — pas de dépendance native (pas de
wkhtmltopdf/weasyprint dans l'image).

Source de vérité unique : les mêmes agrégateurs que l'app et le rapport
Markdown, donc pas de divergence de chiffres.
"""

from __future__ import annotations

from datetime import UTC, datetime
from html import escape
from typing import Any

from logs_analyzer import aggregator, metadata
from logs_analyzer.storage import db_exists, query_dict

_CSS = """
:root { --ink:#0b1220; --muted:#5b6b82; --line:#dfe4ec; --accent:#1f6feb; }
* { box-sizing: border-box; }
body { font-family: -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif;
  color: var(--ink); margin: 0; padding: 32px; background: #fff; }
h1 { font-size: 22px; margin: 0 0 2px; }
h2 { font-size: 14px; text-transform: uppercase; letter-spacing: .08em;
  color: var(--muted); border-bottom: 1px solid var(--line);
  padding-bottom: 4px; margin: 28px 0 10px; }
.sub { color: var(--muted); font-size: 12px; margin: 0 0 4px; }
.kpis { display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; margin-top: 16px; }
.kpi { border: 1px solid var(--line); border-radius: 8px; padding: 10px 12px; }
.kpi .v { font-size: 20px; font-weight: 700; }
.kpi .l { font-size: 10px; text-transform: uppercase; letter-spacing: .1em; color: var(--muted); }
.kpi .s { font-size: 11px; color: var(--muted); margin-top: 2px; }
table { width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 6px; }
th, td { text-align: left; padding: 5px 8px; border-bottom: 1px solid var(--line); }
th { font-size: 10px; text-transform: uppercase; letter-spacing: .08em; color: var(--muted); }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
footer { margin-top: 28px; color: var(--muted); font-size: 11px;
  border-top: 1px solid var(--line); padding-top: 8px; }
@media print {
  body { padding: 0; }
  h2 { break-after: avoid; }
  table { break-inside: auto; }
  tr { break-inside: avoid; }
  @page { margin: 16mm; }
}
"""


def _esc(value: Any) -> str:
    return escape(str(value if value is not None else "—"))


def _num(value: Any) -> str:
    try:
        return f"{int(value):,}".replace(",", " ")  # espace fine insécable
    except (TypeError, ValueError):
        return _esc(value)


def _kpi(label: str, value: str, sub: str = "") -> str:
    sub_html = f'<div class="s">{_esc(sub)}</div>' if sub else ""
    return f'<div class="kpi"><div class="l">{_esc(label)}</div><div class="v">{value}</div>{sub_html}</div>'


def _table(headers: list[tuple[str, bool]], rows: list[list[Any]]) -> str:
    thead = "".join(
        f'<th class="num">{_esc(h)}</th>' if num else f"<th>{_esc(h)}</th>" for h, num in headers
    )
    body = ""
    for row in rows:
        cells = ""
        for (_, num), cell in zip(headers, row, strict=False):
            cls = "num" if num else ""
            mono = " mono" if not num else ""
            cells += f'<td class="{cls}{mono}">{_num(cell) if num else _esc(cell)}</td>'
        body += f"<tr>{cells}</tr>"
    return f"<table><thead><tr>{thead}</tr></thead><tbody>{body}</tbody></table>"


def render_html_report(session_id: str) -> str:
    """Construit le rapport HTML autonome d'une session."""
    sess = metadata.get_session(session_id)
    label = sess.label if sess else session_id
    site = sess.site_url if sess else ""
    stats = aggregator.stats_summary(session_id) or {}
    coverage = aggregator.coverage_gaps(session_id) or {}
    bots = aggregator.hits_by_bot_family(session_id) or []
    try:
        waste = aggregator.crawl_waste_breakdown(session_id, bot_family="googlebot") or {}
    except Exception:
        waste = {}

    generated = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    window = f"{stats.get('window_start') or '—'} → {stats.get('window_end') or '—'}"
    gb_hits = sess.googlebot_hits if sess and sess.googlebot_hits else 0

    kpis = "".join(
        [
            _kpi("Hits totaux", _num(stats.get("total_hits", 0))),
            _kpi("Hits Googlebot", _num(gb_hits)),
            _kpi("URLs uniques", _num(stats.get("unique_urls", 0))),
            _kpi(
                "Waste crawl",
                f"{waste.get('waste_pct', 0):.0f} %" if waste else "—",
                "Googlebot",
            ),
            _kpi(
                "Couverture",
                f"{coverage.get('day_coverage_pct', 0):.0f} %" if coverage else "—",
                f"{coverage.get('days_present', 0)}/{coverage.get('days_expected', 0)} j"
                if coverage
                else "",
            ),
        ]
    )

    bots_table = _table(
        [
            ("Bot", False),
            ("Hits", True),
            ("Vérifiés", True),
            ("Spoofés", True),
            ("TTFB moy. (ms)", True),
        ],
        [
            [
                b.get("bot_family"),
                b.get("hits"),
                b.get("verified"),
                b.get("spoofed"),
                b.get("avg_response_ms"),
            ]
            for b in bots
        ],
    )

    waste_rows = (
        _table(
            [("Catégorie", False), ("Hits", True), ("%", True)],
            [
                ["4xx", waste.get("hits_4xx", 0), f"{waste.get('pct_4xx', 0):.1f}"],
                ["5xx", waste.get("hits_5xx", 0), f"{waste.get('pct_5xx', 0):.1f}"],
                ["3xx", waste.get("hits_3xx", 0), f"{waste.get('pct_3xx', 0):.1f}"],
                ["noindex", waste.get("hits_noindex", 0), f"{waste.get('pct_noindex', 0):.1f}"],
                [
                    "URLs paramétrées",
                    waste.get("hits_with_params", 0),
                    f"{waste.get('pct_with_params', 0):.1f}",
                ],
                ["Statique", waste.get("hits_static", 0), f"{waste.get('pct_static', 0):.1f}"],
            ],
        )
        if waste
        else "<p class='sub'>Aucune donnée de gaspillage.</p>"
    )

    status_html = _status_table(session_id)
    top_html = _top_urls_table(session_id)

    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<title>Rapport — {_esc(label)}</title>
<style>{_CSS}</style></head>
<body>
  <h1>Rapport de session — {_esc(label)}</h1>
  <p class="sub mono">{_esc(site)}</p>
  <p class="sub">Fenêtre observée : {_esc(window)} · Généré le {_esc(generated)}</p>
  <div class="kpis">{kpis}</div>

  <h2>Activité des bots</h2>
  {bots_table}

  <h2>Gaspillage du crawl Googlebot</h2>
  {waste_rows}

  <h2>Codes de statut Googlebot</h2>
  {status_html}

  <h2>Top URLs Googlebot</h2>
  {top_html}

  <footer>Crawl Observatory — rapport imprimable. Utilisez « Imprimer → Enregistrer en PDF ».</footer>
</body></html>"""


def _status_table(session_id: str) -> str:
    if not db_exists(session_id):
        return "<p class='sub'>Aucune donnée.</p>"
    rows = query_dict(
        session_id,
        """
        SELECT
            CASE
                WHEN status BETWEEN 200 AND 299 THEN '2xx'
                WHEN status BETWEEN 300 AND 399 THEN '3xx'
                WHEN status BETWEEN 400 AND 499 THEN '4xx'
                WHEN status BETWEEN 500 AND 599 THEN '5xx'
                ELSE 'autre'
            END AS bucket,
            COUNT(*) AS hits
        FROM log_hits
        WHERE bot_family = 'googlebot'
        GROUP BY bucket ORDER BY bucket
        """,
    )
    return _table(
        [("Bucket", False), ("Hits", True)],
        [[r["bucket"], r["hits"]] for r in rows],
    )


def _top_urls_table(session_id: str) -> str:
    if not db_exists(session_id):
        return "<p class='sub'>Aucune donnée.</p>"
    rows = query_dict(
        session_id,
        """
        SELECT url_path, COUNT(*) AS hits
        FROM log_hits WHERE bot_family = 'googlebot'
        GROUP BY url_path ORDER BY hits DESC LIMIT 20
        """,
    )
    return _table(
        [("URL", False), ("Hits", True)],
        [[r["url_path"], r["hits"]] for r in rows],
    )
