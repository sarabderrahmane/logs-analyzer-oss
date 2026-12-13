"""Pattern gsc_no_crawl_opportunity : impressions GSC sans crawl Googlebot."""

from __future__ import annotations

from logs_analyzer import aggregator_gsc
from logs_analyzer.insights.engine import InsightDraft
from logs_analyzer.storage import db_exists


class GscNoCrawlOpportunityPattern:
    name = "gsc_no_crawl_opportunity"

    def detect(self, session_id: str) -> list[InsightDraft]:
        if not db_exists(session_id):
            return []

        min_impressions = 100
        rows = aggregator_gsc.pages_with_impressions_no_crawl(
            session_id,
            bot_family="googlebot",
            min_impressions=min_impressions,
            limit=10,
        )
        if not rows:
            return []

        total_sample_impressions = sum(int(row.get("impressions") or 0) for row in rows)
        top_impressions = int(rows[0].get("impressions") or 0)
        severity = "major"
        if top_impressions >= 1000 or total_sample_impressions >= 5000:
            severity = "critical"
        elif total_sample_impressions < 500 and len(rows) < 3:
            severity = "minor"

        sample_pages = [
            {
                "page_url": row.get("page_url"),
                "impressions": int(row.get("impressions") or 0),
                "clicks": int(row.get("clicks") or 0),
                "position": row.get("position"),
            }
            for row in rows[:5]
        ]

        return [
            InsightDraft(
                pattern=self.name,
                severity=severity,
                title=f"{len(rows)} pages avec impressions GSC mais sans crawl Googlebot",
                summary=(
                    f"{len(rows)} pages ont au moins {min_impressions} impressions "
                    "Search Console, mais aucun hit Googlebot observe dans les logs. "
                    "Prioriser maillage interne, sitemap, canonicals et verification "
                    "robots/noindex."
                ),
                evidence={
                    "impact": "high",
                    "effort": "medium",
                    "recommended_actions": [
                        "Ajouter les pages prioritaires au sitemap si elles sont indexables",
                        "Creer ou renforcer des liens internes vers ces pages",
                        "Verifier canonicals, robots.txt et noindex",
                    ],
                    "bot_family": "googlebot",
                    "min_impressions": min_impressions,
                    "pages_in_sample": len(rows),
                    "total_sample_impressions": total_sample_impressions,
                    "top_impressions": top_impressions,
                    "sample_pages": sample_pages,
                },
                score=min(100, int((total_sample_impressions**0.5) * 2 + len(rows) * 5)),
            )
        ]
