"""T-B-25 — Validateurs partagés (Query params communs).

Fournit des `Annotated[type, Query(...)]` réutilisables qui expriment
les bornes officielles de l'API publique :

    - `LimitParam`     : 1 ≤ limit ≤ 1000   (default 50)
    - `OffsetParam`    : 0 ≤ offset         (default 0)
    - `MinHitsParam`   : 0 ≤ min_hits       (default 1)
    - `MinDaysParam`   : 1 ≤ min_days ≤ 365 (default 30)
    - `BotFamilyParam` : str non vide, ≤ 64 chars (Literal pas approprié
      car le set évolue avec T-M-07 / T-B-08).
    - `OptionalBotFamilyParam` : pareil mais `None` autorisé.

Les bornes sont reflétées dans le schéma OpenAPI (et donc dans
`api-types.ts`), ce qui permet au frontend de pré-valider côté client.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Query

# ---------------------------------------------------------------------------
# Limit / offset / pagination
# ---------------------------------------------------------------------------

LimitParam = Annotated[
    int,
    Query(
        ge=1,
        le=1000,
        description="Nombre max d'items retournés. Plafonné à 1000.",
    ),
]

OffsetParam = Annotated[
    int,
    Query(
        ge=0,
        description="Décalage pour pagination simple (deprecated en faveur de Page[T] T-B-18).",
    ),
]


# ---------------------------------------------------------------------------
# Filtres analytics
# ---------------------------------------------------------------------------

MinHitsParam = Annotated[
    int,
    Query(
        ge=0,
        le=1_000_000,
        description="Filtre : ne retourne que les URLs avec ≥ ce nombre de hits.",
    ),
]

MinDaysParam = Annotated[
    int,
    Query(
        ge=1,
        le=365,
        description=(
            "Filtre : nombre de jours sans hit pour considérer une URL "
            "comme `stale`. Borne supérieure 365 (1 an)."
        ),
    ),
]

BotFamilyParam = Annotated[
    str,
    Query(
        min_length=1,
        max_length=64,
        pattern=r"^[a-z][a-z0-9_]+$",
        description=(
            "Identifiant snake_case de la famille de bot. Les valeurs "
            "réelles sont définies par `bot_verifier`. Liste typique : "
            "googlebot, bingbot, gptbot, claudebot, perplexitybot, ..."
        ),
    ),
]

OptionalBotFamilyParam = Annotated[
    str | None,
    Query(
        min_length=1,
        max_length=64,
        pattern=r"^[a-z][a-z0-9_]+$",
        description=(
            "Filtre optionnel par famille de bot (cf. BotFamilyParam). None = toutes les familles."
        ),
    ),
]
