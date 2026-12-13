"""Pattern gsc_crawl_waste : crawl Googlebot sans clic GSC."""

from __future__ import annotations

from logs_analyzer import aggregator_gsc
from logs_analyzer.insights.engine import InsightDraft
from logs_analyzer.storage import db_exists, query


class GscCrawlWastePattern:
    name = "gsc_crawl_waste"

    def detect(self, session_id: str) -> list[InsightDraft]:
        if not db_exists(session_id):
            return []

        gsc_rows = query(session_id, "SELECT COUNT(*) FROM gsc_pages")
        if not gsc_rows or int(gsc_rows[0][0] or 0) == 0:
            return []

        min_bot_hits = 10
        rows = aggregator_gsc.pages_crawled_no_clicks(
            session_id,
            bot_family="googlebot",
            min_bot_hits=min_bot_hits,
            limit=10,
        )
        if not rows:
            return []

        wasted_hits = sum(int(row.get("hits") or 0) for row in rows)
        pages_with_impressions = sum(1 for row in rows if int(row.get("impressions") or 0) > 0)
        severity = "major"
        if wasted_hits >= 500 or len(rows) >= 50:
            severity = "critical"
        elif wasted_hits < 100 and pages_with_impressions == 0:
            severity = "minor"

        sample_pages = [
            {
                "url": row.get("url"),
                "hits": int(row.get("hits") or 0),
                "clicks": int(row.get("clicks") or 0),
                "impressions": int(row.get("impressions") or 0),
            }
            for row in rows[:5]
        ]

        return [
            InsightDraft(
                pattern=self.name,
                severity=severity,
                title=f"{wasted_hits} hits Googlebot sur pages sans clic GSC",
                summary=(
                    f"{len(rows)} pages ont au moins {min_bot_hits} hits Googlebot "
                    "mais 0 clic Search Console. Revoir indexabilite, intention, "
                    "qualite de contenu, canonicals et regles de crawl avant "
                    "d'y laisser du budget."
                ),
                evidence={
                    "impact": "medium",
                    "effort": "medium",
                    "recommended_actions": [
                        "Identifier si ces pages doivent etre indexees ou desindexees",
                        "Reduire les liens internes vers les pages sans valeur SEO",
                        "Ameliorer contenu, intention ou canonical si elles doivent performer",
                    ],
                    "bot_family": "googlebot",
                    "min_bot_hits": min_bot_hits,
                    "pages_in_sample": len(rows),
                    "pages_with_impressions": pages_with_impressions,
                    "wasted_hits": wasted_hits,
                    "sample_pages": sample_pages,
                },
                score=min(100, int((wasted_hits**0.5) * 6 + len(rows) * 3)),
            )
        ]
