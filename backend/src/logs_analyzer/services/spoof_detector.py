"""T-B-42 — Spoof radar.

Détection heuristique des bots IA usurpés. Combine 3 signaux :

1. **UA d'un bot IA + IP hors range officiel** : le bot est listé dans
   :data:`AI_FAMILIES` ; l'opérateur publie ses CIDR (Google/OpenAI/
   Perplexity/CCBot) ; mais l'IP n'y figure pas.
2. **IP avec UA polymorphe** : la même IP a hit avec plusieurs UA
   distincts dans la fenêtre. Indique un crawler générique qui change
   d'identité (souvent observé en spoofing).
3. **Volume anomalie** : datacenter ASN + volume hits > seuil.
   Désactivé par défaut (pas de licence MaxMind) ; documenté pour
   activation future.

Score 0-100 : agrégation pondérée. Plus haut = plus suspect.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from logs_analyzer.aggregator_ai import AI_FAMILIES
from logs_analyzer.bot_verifier import _OPERATOR_FAMILIES
from logs_analyzer.services.ip_ranges_service import get_service
from logs_analyzer.storage import db_exists, query, query_dict

# Familles dont l'opérateur publie ses CIDR (et donc une IP hors range
# est un signal fort de spoof).
_FAMILIES_WITH_PUBLIC_RANGES: set[str] = set()
for _families in _OPERATOR_FAMILIES.values():
    _FAMILIES_WITH_PUBLIC_RANGES.update(_families)


@dataclass
class SpoofSignal:
    client_ip: str
    family: str
    hits: int
    score: int
    reasons: list[str]
    # Phase 3.1 — hits dont l'authenticité reste indéterminée (timeout DNS,
    # IP privée, ranges non chargées). Permet à l'UI d'afficher
    # l'incertitude au lieu de la confondre avec du spoof avéré.
    inconclusive_hits: int = 0


def detect_spoofs(session_id: str, *, top: int = 50) -> list[SpoofSignal]:
    """Retourne les top-N (IP, family) suspects, triés par score décroissant.

    Algorithme :

    1. Pour chaque (ip, family) où family ∈ AI_FAMILIES :
        - Si family dans :data:`_FAMILIES_WITH_PUBLIC_RANGES` ET l'IP
          n'est pas dans l'IpRangeStore de l'opérateur revendiqué : +60.
        - Si la même IP a >1 user-agent distinct sur la session : +30.
        - Si bot_spoofed = TRUE déjà sur certains hits : +10 (déjà tagué
          par le pipeline FCrDNS, on remonte la suspicion).
        - Score plafonné à 100.
    2. Filtre score > 0, trie desc, cap ``top``.
    """
    if not db_exists(session_id):
        return []

    families_list = sorted(AI_FAMILIES)
    placeholders = ",".join(["?"] * len(families_list))

    # 1) Récupère les agrégats par (ip, family)
    agg_rows = query_dict(
        session_id,
        f"""
        SELECT
            client_ip,
            bot_family AS family,
            COUNT(*) AS hits,
            SUM(CASE WHEN bot_spoofed THEN 1 ELSE 0 END) AS spoof_hits,
            SUM(CASE WHEN bot_verification = 'inconclusive' THEN 1 ELSE 0 END)
                AS inconclusive_hits
        FROM log_hits
        WHERE bot_family IN ({placeholders})
          AND client_ip IS NOT NULL
          AND client_ip <> ''
        GROUP BY client_ip, bot_family
        """,  # noqa: S608 — placeholders whitelist Python
        tuple(families_list),
    )
    if not agg_rows:
        return []

    # 2) Pour la famille IP polymorphe (signal #2), récupère DISTINCT(ua) par IP
    poly_rows = query(
        session_id,
        f"""
        SELECT client_ip, COUNT(DISTINCT user_agent) AS ua_count
        FROM log_hits
        WHERE bot_family IN ({placeholders})
          AND client_ip IS NOT NULL
          AND client_ip <> ''
        GROUP BY client_ip
        """,  # noqa: S608
        tuple(families_list),
    )
    poly_by_ip: dict[str, int] = {row[0]: int(row[1] or 0) for row in poly_rows}

    # 3) IP store
    store = get_service().store

    out: list[SpoofSignal] = []
    for r in agg_rows:
        ip = r["client_ip"]
        family = r["family"]
        hits = int(r["hits"] or 0)
        spoof_hits = int(r["spoof_hits"] or 0)

        score = 0
        reasons: list[str] = []

        # Signal 1 : IP hors range officiel
        if family in _FAMILIES_WITH_PUBLIC_RANGES:
            op = store.operator_for_ip(ip)
            # Reverse map : famille → opérateur attendu
            expected_op = None
            for _op, fams in _OPERATOR_FAMILIES.items():
                if family in fams:
                    expected_op = _op
                    break
            if expected_op is not None and op != expected_op:
                score += 60
                reasons.append("ip_outside_official_range")

        # Signal 2 : UA polymorphe
        if poly_by_ip.get(ip, 0) > 1:
            score += 30
            reasons.append("polymorphic_user_agent")

        # Signal 3 : déjà flag spoof par le pipeline (FCrDNS / IP range)
        if spoof_hits > 0:
            score += 10
            reasons.append("pipeline_flagged_spoofed")

        if score == 0:
            continue
        score = min(100, score)
        out.append(
            SpoofSignal(
                client_ip=ip,
                family=family,
                hits=hits,
                score=score,
                reasons=reasons,
                inconclusive_hits=int(r["inconclusive_hits"] or 0),
            )
        )

    out.sort(key=lambda s: (-s.score, -s.hits))
    return out[:top]


def to_dict(signals: list[SpoofSignal]) -> list[dict[str, Any]]:
    """Convertit en dicts pour Pydantic / API."""
    return [
        {
            "client_ip": s.client_ip,
            "family": s.family,
            "hits": s.hits,
            "score": s.score,
            "reasons": s.reasons,
            "inconclusive_hits": s.inconclusive_hits,
        }
        for s in signals
    ]
