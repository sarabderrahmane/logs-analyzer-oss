"""Instrumentation DuckDB — log les requêtes lentes.

Utilisation :

    from logs_analyzer.observability.slow_query import timed_query

    with timed_query(label="dashboard_summary", session_id=session_id):
        rows = conn.execute(SQL).fetchall()

Si la durée dépasse ``settings.slow_db_query_log_ms`` (défaut 500ms), un
event ``slow_db_query`` est loggé avec ``label``, ``session_id``, ``duration_ms``.
Sinon, silencieux (zero coût hors une comparaison float).

Donne le signal "quel block SQL coûte" sans spammer les logs des requêtes
courtes. À câbler dans les aggregators chauds (top_urls, dashboard_summary,
hits_timeline, by_template) pour identifier ce qu'il faut matérialiser.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager

import structlog

from logs_analyzer.config import get_settings

log = structlog.get_logger("logs_analyzer.slow_query")


@contextmanager
def timed_query(*, label: str, session_id: str | None = None) -> Iterator[None]:
    """Mesure le bloc et logge `slow_db_query` si > seuil.

    `label` : identifiant logique de la requête (nom de fonction aggregator
    ou clé descriptive). `session_id` : facultatif mais recommandé pour
    pouvoir reproduire localement.
    """
    threshold = get_settings().slow_db_query_log_ms
    if threshold <= 0:
        # Désactivé : on ne paie même pas le perf_counter.
        yield
        return
    start = time.perf_counter()
    try:
        yield
    finally:
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        if duration_ms >= threshold:
            log.warning(
                "slow_db_query",
                label=label,
                session_id=session_id,
                duration_ms=duration_ms,
                threshold_ms=threshold,
            )
