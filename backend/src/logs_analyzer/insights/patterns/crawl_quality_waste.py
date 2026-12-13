"""Pattern crawl_quality_waste : budget bot sur URLs faibles au crawl."""

from __future__ import annotations

from typing import Any

from logs_analyzer import aggregator_crawl
from logs_analyzer.insights.engine import InsightDraft
from logs_analyzer.storage import db_exists


class CrawlQualityWastePattern:
    name = "crawl_quality_waste"

    def detect(self, session_id: str) -> list[InsightDraft]:
        if not db_exists(session_id):
            return []

        drafts: list[InsightDraft] = []
        drafts.extend(self._indexability(session_id))
        drafts.extend(self._canonical(session_id))
        drafts.extend(self._statuses(session_id))
        return drafts

    def _indexability(self, session_id: str) -> list[InsightDraft]:
        rows = aggregator_crawl.indexability_waste(
            session_id,
            bot_family="googlebot",
            limit=10,
        )
        if not rows:
            return []
        hits = sum(int(row.get("hits") or 0) for row in rows)
        severity = "critical" if hits >= 100 else "major"
        if hits < 20:
            severity = "minor"
        return [
            InsightDraft(
                pattern=self.name,
                severity=severity,
                title=f"{hits} hits Googlebot sur pages non-indexables",
                summary=(
                    f"{len(rows)} pages non-indexables consomment du crawl "
                    "Googlebot. Prioriser noindex volontaires, blocages robots, "
                    "erreurs d'indexability et maillage vers ces URLs."
                ),
                evidence={
                    "impact": "high",
                    "effort": "low",
                    "recommended_actions": [
                        "Retirer les pages noindex des liens internes et du sitemap",
                        "Confirmer que le noindex est volontaire",
                        "Corriger les pages qui devraient etre indexables",
                    ],
                    "category": "non_indexable",
                    "bot_family": "googlebot",
                    "pages_in_sample": len(rows),
                    "hits": hits,
                    "sample_pages": self._sample(rows, "url"),
                },
                score=min(100, int((hits**0.5) * 8 + len(rows) * 4)),
            )
        ]

    def _canonical(self, session_id: str) -> list[InsightDraft]:
        rows = aggregator_crawl.canonical_waste(
            session_id,
            bot_family="googlebot",
            limit=10,
        )
        if not rows:
            return []
        hits = sum(int(row.get("hits") or 0) for row in rows)
        severity = "critical" if hits >= 100 else "major"
        if hits < 20:
            severity = "minor"
        return [
            InsightDraft(
                pattern=self.name,
                severity=severity,
                title=f"{hits} hits Googlebot sur pages canonicalisees",
                summary=(
                    f"{len(rows)} pages canonical non-self recoivent du crawl. "
                    "Verifier liens internes, sitemaps et canonicals pour envoyer "
                    "Googlebot directement vers les URLs canoniques."
                ),
                evidence={
                    "impact": "medium",
                    "effort": "low",
                    "recommended_actions": [
                        "Remplacer les liens internes par les URLs canoniques",
                        "Retirer les URLs canonicalisees du sitemap",
                        "Verifier que les canonicals ciblent bien les pages preferrees",
                    ],
                    "category": "canonical_non_self",
                    "bot_family": "googlebot",
                    "pages_in_sample": len(rows),
                    "hits": hits,
                    "sample_pages": self._sample(rows, "url"),
                },
                score=min(100, int((hits**0.5) * 8 + len(rows) * 4)),
            )
        ]

    def _statuses(self, session_id: str) -> list[InsightDraft]:
        rows = [
            row
            for row in aggregator_crawl.status_waste_by_crawl_status(
                session_id,
                bot_family="googlebot",
            )
            if int(row.get("crawl_status") or 0) >= 300 and int(row.get("hits") or 0) > 0
        ]
        if not rows:
            return []
        hits = sum(int(row.get("hits") or 0) for row in rows)
        urls = sum(int(row.get("urls") or 0) for row in rows)
        worst_status = int(rows[0].get("crawl_status") or 0)
        severity = (
            "critical" if any(int(row.get("crawl_status") or 0) >= 500 for row in rows) else "major"
        )
        if hits < 20 and worst_status < 500:
            severity = "minor"
        return [
            InsightDraft(
                pattern=self.name,
                severity=severity,
                title=f"{hits} hits Googlebot sur URLs crawlees en 3xx/4xx/5xx",
                summary=(
                    f"{urls} URLs avec statut crawl non-200 recoivent du crawl "
                    "Googlebot. Corriger redirects, 404/410 utiles, erreurs 5xx "
                    "et liens internes vers ces URLs."
                ),
                evidence={
                    "impact": "high",
                    "effort": "medium",
                    "recommended_actions": [
                        "Corriger les liens internes vers URLs 3xx/4xx/5xx",
                        "Stabiliser les erreurs serveur avant recrawl",
                        "Conserver uniquement les 410/404 volontaires sans maillage actif",
                    ],
                    "category": "crawl_status",
                    "bot_family": "googlebot",
                    "statuses": [
                        {
                            "crawl_status": int(row.get("crawl_status") or 0),
                            "urls": int(row.get("urls") or 0),
                            "hits": int(row.get("hits") or 0),
                        }
                        for row in rows
                    ],
                    "hits": hits,
                    "urls": urls,
                },
                score=min(100, int((hits**0.5) * 8 + urls * 2)),
            )
        ]

    def _sample(self, rows: list[dict[str, Any]], url_key: str) -> list[dict[str, Any]]:
        return [
            {
                key: row.get(key)
                for key in (
                    url_key,
                    "hits",
                    "crawl_status",
                    "index_reason",
                    "canonical",
                    "canonical_is_self",
                )
                if key in row
            }
            for row in rows[:5]
        ]
