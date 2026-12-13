"""T-B-43 — Pattern orphan_burst : explosion d'orphans count.

Heuristique simple : si > 30% des URLs Googlebot hits sont sans
``page_template`` (orphan), on flag.
"""

from __future__ import annotations

from logs_analyzer.insights.engine import InsightDraft
from logs_analyzer.storage import db_exists, query


class OrphanBurstPattern:
    name = "orphan_burst"

    def detect(self, session_id: str) -> list[InsightDraft]:
        if not db_exists(session_id):
            return []
        rows = query(
            session_id,
            """
            SELECT
                COUNT(DISTINCT url_path) AS total,
                COUNT(DISTINCT CASE WHEN page_template IS NULL THEN url_path END) AS orphans
            FROM log_hits
            WHERE bot_family = 'googlebot' AND status BETWEEN 200 AND 299
            """,
        )
        if not rows:
            return []
        total, orphans = rows[0]
        total_i = int(total or 0)
        orphans_i = int(orphans or 0)
        if total_i < 20:
            return []
        pct = orphans_i / total_i * 100.0
        if pct < 30.0:
            return []
        severity = "major" if pct < 60.0 else "critical"
        return [
            InsightDraft(
                pattern=self.name,
                severity=severity,
                title=f"{pct:.0f}% d'URLs orphelines crawlées",
                summary=(
                    f"{orphans_i} URLs sur {total_i} (Googlebot 2xx) sans "
                    "template — pages crawlées qui n'apparaissent dans aucun "
                    "maillage interne. Vérifier sitemap et liens."
                ),
                evidence={
                    "total_urls_crawled": total_i,
                    "orphans": orphans_i,
                    "pct_orphans": round(pct, 1),
                },
                score=min(100, int(pct * 1.2)),
            )
        ]
