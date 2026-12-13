"""T-B-43 — Pattern crawl_drop : Googlebot J vs J-7."""

from __future__ import annotations

from logs_analyzer.insights.engine import InsightDraft
from logs_analyzer.storage import db_exists, query


class CrawlDropPattern:
    name = "crawl_drop"

    def detect(self, session_id: str) -> list[InsightDraft]:
        if not db_exists(session_id):
            return []
        # Hits Googlebot par jour, sur la fenêtre.
        rows = query(
            session_id,
            """
            SELECT date::VARCHAR AS day, COUNT(*) AS hits
            FROM log_hits
            WHERE bot_family = 'googlebot'
            GROUP BY day
            ORDER BY day DESC
            """,
        )
        if len(rows) < 8:
            return []
        last = int(rows[0][1])
        prev = int(rows[7][1]) if len(rows) > 7 else 0
        if prev <= 0:
            return []
        delta = (last - prev) / prev * 100.0
        if delta > -50.0:
            return []
        severity = "critical" if delta < -75.0 else "major"
        return [
            InsightDraft(
                pattern=self.name,
                severity=severity,
                title=f"Crawl Googlebot en chute de {abs(delta):.0f}% J vs J-7",
                summary=(
                    f"Hits Googlebot J ({rows[0][0]}) = {last} "
                    f"vs J-7 ({rows[7][0]}) = {prev}. Indique un blocage "
                    "robots.txt, un 5xx massif ou une perte d'autorité."
                ),
                evidence={
                    "j_day": rows[0][0],
                    "j_hits": last,
                    "j_minus_7_day": rows[7][0],
                    "j_minus_7_hits": prev,
                    "delta_pct": round(delta, 1),
                },
                score=min(100, int(abs(delta))),
            )
        ]
