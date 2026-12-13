"""T-B-43 — Pattern static_waste : >30% des hits sur du statique."""

from __future__ import annotations

from logs_analyzer.insights.engine import InsightDraft
from logs_analyzer.storage import db_exists, query


class StaticWastePattern:
    name = "static_waste"

    def detect(self, session_id: str) -> list[InsightDraft]:
        if not db_exists(session_id):
            return []
        rows = query(
            session_id,
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN url_path LIKE '%.js' OR url_path LIKE '%.css'
                              OR url_path LIKE '%.woff%' OR url_path LIKE '%.ttf'
                              OR url_path LIKE '%.png' OR url_path LIKE '%.jpg'
                              OR url_path LIKE '%.svg' OR url_path LIKE '%.gif'
                         THEN 1 ELSE 0 END) AS h_static
            FROM log_hits
            WHERE bot_family = 'googlebot'
            """,
        )
        if not rows:
            return []
        total, h_static = rows[0]
        total_i = int(total or 0)
        h_static_i = int(h_static or 0)
        if total_i < 50:
            return []
        pct = h_static_i / total_i * 100.0
        if pct < 30.0:
            return []
        severity = "major" if pct < 50.0 else "critical"
        return [
            InsightDraft(
                pattern=self.name,
                severity=severity,
                title=f"{pct:.0f}% du budget crawl Googlebot brûlé sur du statique",
                summary=(
                    f"{h_static_i} hits sur des assets (.js/.css/images/fonts) "
                    f"sur {total_i} total. Optimiser le caching HTTP / "
                    "consolider les bundles."
                ),
                evidence={
                    "total_hits": total_i,
                    "static_hits": h_static_i,
                    "pct": round(pct, 1),
                },
                score=min(100, int(pct * 1.5)),
            )
        ]
