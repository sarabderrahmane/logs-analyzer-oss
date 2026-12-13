"""T-B-43 — Pattern spike_5xx : >1% 5xx sur 1h glissante."""

from __future__ import annotations

from logs_analyzer.insights.engine import InsightDraft
from logs_analyzer.storage import db_exists, query


class Spike5xxPattern:
    name = "5xx_spike"

    def detect(self, session_id: str) -> list[InsightDraft]:
        if not db_exists(session_id):
            return []
        # Group by hour, calc pct 5xx vs total.
        rows = query(
            session_id,
            """
            WITH buckets AS (
                SELECT date_trunc('hour', ts) AS hour_bucket, status
                FROM log_hits
            )
            SELECT
                strftime(hour_bucket, '%Y-%m-%dT%H:00') AS hour,
                COUNT(*) AS total,
                SUM(CASE WHEN status >= 500 THEN 1 ELSE 0 END) AS h5
            FROM buckets
            GROUP BY hour_bucket
            HAVING total >= 50
            ORDER BY h5 DESC
            LIMIT 5
            """,
        )
        worst: tuple[str, int, int, float] | None = None
        for hour, total, h5 in rows:
            total_i = int(total)
            h5_i = int(h5)
            if total_i == 0:
                continue
            pct = h5_i / total_i * 100.0
            if pct > 1.0 and (worst is None or pct > worst[3]):
                worst = (hour, total_i, h5_i, pct)
        if worst is None:
            return []
        hour, total_i, h5_i, pct = worst
        severity = "critical" if pct > 5.0 else "major"
        return [
            InsightDraft(
                pattern=self.name,
                severity=severity,
                title=f"Pic de 5xx : {pct:.1f}% à {hour}",
                summary=(
                    f"{h5_i} hits 5xx sur {total_i} dans l'heure {hour}. "
                    "Vérifier les erreurs serveur et l'indexation."
                ),
                evidence={
                    "hour": hour,
                    "total_hits": total_i,
                    "hits_5xx": h5_i,
                    "pct_5xx": round(pct, 2),
                },
                score=min(100, int(pct * 10)),
            )
        ]
