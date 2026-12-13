"""T-B-43 — Insights engine.

Détecte des patterns d'anomalie SEO sur une session post-ingest. Chaque
pattern produit 0..N :class:`InsightDraft` que :func:`run_engine` persiste
en SQLite metadata via :mod:`logs_analyzer.insights.store`.

Patterns inclus en V1 :

- :mod:`patterns.crawl_drop` : -50% J/J-7 sur Googlebot.
- :mod:`patterns.spike_5xx` : >1% 5xx sur 1h glissante.
- :mod:`patterns.orphan_burst` : explosion d'orphans count sur 7j.
- :mod:`patterns.ai_bot_new_arrival` : nouvelle famille IA dans la fenêtre.
- :mod:`patterns.template_imbalance` : >60% du budget crawl sur 1 template.
- :mod:`patterns.static_waste` : >30% des hits Googlebot sur du statique.

Le frontend consomme l'output via ``GET /sessions/{id}/insights`` qui
trie par severity (critical > major > minor) puis score décroissant.
"""

from __future__ import annotations

from logs_analyzer.insights.engine import (
    InsightDraft,
    InsightPattern,
    default_patterns,
    run_engine,
)

__all__ = [
    "InsightDraft",
    "InsightPattern",
    "default_patterns",
    "run_engine",
]
