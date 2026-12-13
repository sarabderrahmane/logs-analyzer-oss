"""Phase 6.1 étape 2 — résolution serveur des segments nommés.

``?segment_id=<id>`` sur un endpoint analytics résout le segment nommé
(table ``segments``, phase 6.1 étape 1) et injecte ses paramètres dans
les dépendances de filtres. Les paramètres explicites de la requête
gardent la priorité : ``?segment_id=X&section=produit`` applique X mais
avec ``section=produit``.

C'est ce qui rend les segments « vivants » : un export planifié, une
alerte ou un client API qui référence ``segment_id`` suit les
modifications du segment au lieu d'en figer une copie.

La dépendance est partagée par ``url_filters_query`` et
``segment_filters_query`` — le cache de dépendances FastAPI garantit
une seule lecture SQLite par requête.

Limitation connue : sur les endpoints où ``bot_family`` a un défaut
produit (ex. top-urls force ``googlebot``), le ``bot_family`` d'un
segment nommé ne s'applique pas — impossible de distinguer « défaut »
de « choix explicite ». Il s'applique sur les endpoints à
``bot_family`` optionnel (/bots, timelines multi-bots…). À revisiter
si les défauts sont harmonisés.
"""

from __future__ import annotations

import json
from typing import Annotated

from fastapi import HTTPException, Query

from logs_analyzer.sqlite_util import connect_metadata


def named_segment_params(
    segment_id: Annotated[
        str | None,
        Query(
            max_length=64,
            description=(
                "Phase 6.1 — id d'un segment nommé (POST "
                "/sessions/{id}/segments). Ses paramètres s'appliquent "
                "comme valeurs par défaut ; tout paramètre explicite de "
                "la requête garde la priorité."
            ),
        ),
    ] = None,
) -> dict[str, str] | None:
    """Charge les params du segment nommé, ou None sans ``segment_id``."""
    if not segment_id:
        return None
    conn = connect_metadata()
    try:
        row = conn.execute(
            "SELECT params_json FROM segments WHERE id = ?", (segment_id,)
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        raise HTTPException(status_code=404, detail=f"segment not found: {segment_id}")
    try:
        params = json.loads(row[0] or "{}")
    except json.JSONDecodeError:
        return {}
    return {k: str(v) for k, v in params.items() if v is not None and v != ""}


def named_int(named: dict[str, str], key: str) -> int | None:
    """Entier d'un param de segment, 422 si la valeur stockée est invalide."""
    raw = named.get(key)
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail=f"segment param {key} invalid: {raw!r}"
        ) from exc


def named_bool(named: dict[str, str], key: str) -> bool | None:
    """Booléen d'un param de segment (mêmes littéraux que FastAPI Query)."""
    raw = named.get(key)
    if raw is None:
        return None
    lowered = raw.strip().lower()
    if lowered in ("true", "1", "yes", "on"):
        return True
    if lowered in ("false", "0", "no", "off"):
        return False
    raise HTTPException(status_code=422, detail=f"segment param {key} invalid: {raw!r}")
