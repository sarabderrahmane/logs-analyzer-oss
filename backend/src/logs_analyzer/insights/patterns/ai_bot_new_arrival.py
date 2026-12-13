"""T-B-43 — Pattern ai_bot_new_arrival : famille IA hit pour la 1re fois.

Heuristique : famille IA dont le 1er hit est dans les 7 derniers jours
de la fenêtre. Indique que l'écosystème IA s'intéresse au site.
"""

from __future__ import annotations

from logs_analyzer.aggregator_ai import AI_FAMILIES
from logs_analyzer.insights.engine import InsightDraft
from logs_analyzer.storage import db_exists, query


class AiBotNewArrivalPattern:
    name = "ai_bot_new_arrival"

    def detect(self, session_id: str) -> list[InsightDraft]:
        if not db_exists(session_id):
            return []
        rows = query(
            session_id,
            "SELECT MIN(ts), MAX(ts) FROM log_hits",
        )
        if not rows or rows[0][0] is None:
            return []
        first_seen, last_seen = rows[0]
        # Fenêtre couvre <8j → on ne peut pas distinguer "nouvelle arrivée"
        if (last_seen - first_seen).days < 7:
            return []

        ph = ",".join(["?"] * len(AI_FAMILIES))
        per_fam = query(
            session_id,
            f"""
            SELECT bot_family, MIN(ts) AS first_hit, COUNT(*) AS hits
            FROM log_hits
            WHERE bot_family IN ({ph})
            GROUP BY bot_family
            ORDER BY hits DESC
            """,  # noqa: S608
            tuple(AI_FAMILIES),
        )
        cutoff = last_seen - (last_seen - first_seen) / 4  # 25% derniers
        out: list[InsightDraft] = []
        for family, first_hit, hits in per_fam:
            if first_hit >= cutoff:
                out.append(
                    InsightDraft(
                        pattern=self.name,
                        severity="info",
                        title=f"Nouvelle arrivée bot IA : {family}",
                        summary=(
                            f"{family} a commencé à crawler le site le "
                            f"{first_hit.strftime('%Y-%m-%d')} "
                            f"({int(hits)} hits depuis). Le site entre dans "
                            "le radar de cette famille IA."
                        ),
                        evidence={
                            "family": family,
                            "first_hit": first_hit.isoformat(),
                            "hits": int(hits),
                        },
                        score=min(80, int(hits)),
                    )
                )
        return out
