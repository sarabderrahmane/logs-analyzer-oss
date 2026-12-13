"""T-B-43 — Pattern template_imbalance : >60% du budget crawl sur 1 template."""

from __future__ import annotations

from logs_analyzer.insights.engine import InsightDraft
from logs_analyzer.storage import db_exists, query


class TemplateImbalancePattern:
    name = "template_imbalance"

    def detect(self, session_id: str) -> list[InsightDraft]:
        if not db_exists(session_id):
            return []
        rows = query(
            session_id,
            """
            SELECT
                COALESCE(page_template, '__unknown__') AS template,
                COUNT(*) AS hits
            FROM log_hits
            WHERE bot_family = 'googlebot'
            GROUP BY template
            ORDER BY hits DESC
            """,
        )
        if not rows:
            return []
        total = sum(int(r[1]) for r in rows)
        if total == 0:
            return []
        top_template, top_hits = rows[0]
        if top_template == "__unknown__":
            # Pas de template assigné — déjà couvert par orphan_burst.
            return []
        pct = int(top_hits) / total * 100.0
        if pct < 60.0:
            return []
        severity = "major" if pct < 80.0 else "critical"
        return [
            InsightDraft(
                pattern=self.name,
                severity=severity,
                title=f"Template '{top_template}' absorbe {pct:.0f}% du crawl",
                summary=(
                    f"Sur {total} hits Googlebot, {int(top_hits)} portent "
                    f"le template '{top_template}'. Déséquilibre du budget "
                    "crawl — risque que d'autres sections soient sous-crawlées."
                ),
                evidence={
                    "template": top_template,
                    "hits": int(top_hits),
                    "total_hits": total,
                    "pct": round(pct, 1),
                },
                score=min(100, int(pct)),
            )
        ]
