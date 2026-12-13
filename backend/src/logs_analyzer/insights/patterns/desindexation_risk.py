"""Pattern desindexation_risk : URLs silencieuses pour Googlebot."""

from __future__ import annotations

from logs_analyzer import aggregator
from logs_analyzer.insights.engine import InsightDraft
from logs_analyzer.storage import db_exists


class DesindexationRiskPattern:
    name = "desindexation_risk"

    def detect(self, session_id: str) -> list[InsightDraft]:
        if not db_exists(session_id):
            return []

        days_threshold = 130
        rows, total = aggregator.pages_at_desindex_risk_page(
            session_id,
            days_threshold=days_threshold,
            bot_family="googlebot",
            limit=5,
            offset=0,
        )
        if total <= 0 or not rows:
            return []

        worst = int(rows[0].get("days_silent") or 0)
        affected = min(total, 5)
        severity = "major"
        if total >= 100 or worst >= 180:
            severity = "critical"
        elif total < 10 and worst < 160:
            severity = "minor"

        sample_urls = [
            {
                "url_path": row.get("url_path"),
                "last_seen": row.get("last_seen"),
                "days_silent": int(row.get("days_silent") or 0),
                "total_hits": int(row.get("total_hits") or 0),
            }
            for row in rows
        ]

        return [
            InsightDraft(
                pattern=self.name,
                severity=severity,
                title=f"{total} URLs sans Googlebot depuis plus de {days_threshold} jours",
                summary=(
                    f"{total} URLs ont depasse le seuil de {days_threshold} jours "
                    f"sans hit Googlebot, dont {affected} prioritaires dans "
                    "l'echantillon. Prioriser verification d'indexation, "
                    "maillage interne, sitemap et canonicals."
                ),
                evidence={
                    "impact": "high",
                    "effort": "medium",
                    "recommended_actions": [
                        "Verifier l'indexation des URLs prioritaires dans GSC",
                        "Renforcer le maillage interne vers ces pages",
                        "Controler sitemap, canonicals et noindex",
                    ],
                    "bot_family": "googlebot",
                    "days_threshold": days_threshold,
                    "urls_at_risk": total,
                    "worst_days_silent": worst,
                    "sample_urls": sample_urls,
                },
                score=min(100, int((total**0.5) * 10 + max(0, worst - days_threshold) / 2)),
            )
        ]
