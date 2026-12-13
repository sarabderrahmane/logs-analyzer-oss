"""Phase 3 — Agrégations spécifiques aux bots IA.

Vit à côté de :mod:`aggregator` pour ne pas alourdir le module principal :
les KPI IA (T-B-39..42, EXT-5) réutilisent log_hits + bot_subtype
classifié à l'ingest mais nécessitent leurs propres pivots / heatmaps /
score formulas.

Le set ``AI_FAMILIES`` est l'unique source de vérité pour le frontend
(ai-bots tab) et les patterns d'insights.
"""

from __future__ import annotations

from typing import Any

from logs_analyzer.services.robots_parser import (
    RobotsTxt,
    is_disallowed,
    parse_robots,
    rules_for_family,
)
from logs_analyzer.storage import db_exists, query, query_dict

# ---------------------------------------------------------------------------
# Set canonique des familles IA. Reflète bot_verifier (training/fetch/search)
# mais **ne** se mélange pas avec ``is_ai_bot`` pour permettre des évolutions
# divergentes (ex. inclure facebookbot / amazonbot ici un jour mais pas dans
# is_ai_bot, ou l'inverse).
# ---------------------------------------------------------------------------

AI_FAMILIES: tuple[str, ...] = (
    "gptbot",
    "oai_searchbot",
    "chatgpt_user",
    "claudebot",
    "claude_user",
    "claude_web",
    "claude_searchbot",
    "perplexitybot",
    "perplexity_user",
    "applebot_extended",
    "google_extended",
    "ccbot",
    "meta_externalagent",
    "bytespider",
    "mistralai",
)


def _placeholders(n: int) -> str:
    return ",".join(["?"] * n)


# ---------------------------------------------------------------------------
# T-B-39 — coverage : pour chaque famille IA, compteurs + top templates +
# ratio vs Googlebot.
# ---------------------------------------------------------------------------


def ai_coverage(session_id: str, *, top_templates: int = 10) -> dict[str, Any]:
    """Synthèse de couverture des bots IA.

    Retourne ``{families: [...], googlebot_hits, total_ai_hits}`` où chaque
    famille contient ``family``, ``url_count``, ``hits``, ``ratio_vs_googlebot``,
    ``last_hit``, ``top_templates`` (≤ ``top_templates`` items, format
    ``[{template, hits}]``).

    Familles absentes du log : non listées (le frontend gère ses zéros).
    """
    if not db_exists(session_id):
        return {"families": [], "googlebot_hits": 0, "total_ai_hits": 0}

    gb_row = query(
        session_id,
        "SELECT COUNT(*) FROM log_hits WHERE bot_family = 'googlebot'",
    )
    gb_hits = int(gb_row[0][0]) if gb_row else 0

    ph = _placeholders(len(AI_FAMILIES))
    fam_rows = query_dict(
        session_id,
        f"""
        SELECT
            bot_family AS family,
            COUNT(*) AS hits,
            COUNT(DISTINCT url_path) AS url_count,
            MAX(ts)::VARCHAR AS last_hit
        FROM log_hits
        WHERE bot_family IN ({ph})
        GROUP BY bot_family
        ORDER BY hits DESC
        """,  # noqa: S608 — placeholders construits depuis whitelist Python
        tuple(AI_FAMILIES),
    )

    # Top templates par famille
    families_out: list[dict[str, Any]] = []
    total_ai = 0
    for fr in fam_rows:
        family = fr["family"]
        hits = int(fr["hits"] or 0)
        total_ai += hits
        tpl_rows = query_dict(
            session_id,
            """
            SELECT
                COALESCE(page_template, '__unknown__') AS template,
                COUNT(*) AS hits
            FROM log_hits
            WHERE bot_family = ?
            GROUP BY template
            ORDER BY hits DESC
            LIMIT ?
            """,
            (family, top_templates),
        )
        ratio = round(hits / gb_hits * 100, 2) if gb_hits else None
        families_out.append(
            {
                "family": family,
                "hits": hits,
                "url_count": int(fr["url_count"] or 0),
                "ratio_vs_googlebot": ratio,
                "last_hit": fr["last_hit"],
                "top_templates": tpl_rows,
            }
        )

    return {
        "families": families_out,
        "googlebot_hits": gb_hits,
        "total_ai_hits": total_ai,
    }


# ---------------------------------------------------------------------------
# T-B-41 — timeline : pivot date x ai_family.
# ---------------------------------------------------------------------------


def ai_timeline(session_id: str, *, bucket: str = "day") -> list[dict[str, Any]]:
    """Pivot date(/heure) x ai_family.

    Output : liste de ``{bucket_ts, <family_1>: int, <family_2>: int, ...}``.
    Les familles sans hit dans la fenêtre ne sont pas dans le dict (le caller
    pivote en frontend).
    """
    if not db_exists(session_id):
        return []
    if bucket not in ("day", "hour"):
        bucket = "day"
    ts_expr = (
        "date::VARCHAR" if bucket == "day" else "strftime(date_trunc('hour', ts), '%Y-%m-%dT%H:00')"
    )
    ph = _placeholders(len(AI_FAMILIES))
    rows = query(
        session_id,
        f"""
        SELECT {ts_expr} AS bucket_ts, bot_family, COUNT(*) AS hits
        FROM log_hits
        WHERE bot_family IN ({ph})
        GROUP BY bucket_ts, bot_family
        ORDER BY bucket_ts, bot_family
        """,  # noqa: S608 — ts_expr et ph whitelisted
        tuple(AI_FAMILIES),
    )
    pivot: dict[str, dict[str, Any]] = {}
    for ts, family, hits in rows:
        bucket_dict = pivot.setdefault(ts, {"bucket_ts": ts})
        bucket_dict[family] = int(hits)
    return [pivot[k] for k in sorted(pivot)]


# ---------------------------------------------------------------------------
# T-B-40 — compliance robots.txt par famille IA.
# ---------------------------------------------------------------------------


def ai_compliance(
    session_id: str,
    *,
    robots_content: str,
    sample_size: int = 10,
) -> list[dict[str, Any]]:
    """Compte les violations Disallow par famille IA.

    Pour chaque famille listée dans :data:`AI_FAMILIES` qui a des hits dans
    la session, on calcule (allow, disallow) qui s'appliquent à elle (via
    :func:`rules_for_family`), puis on parcourt les URLs distinctes que ce
    bot a hit et on compte combien tombent sous Disallow.

    Output : liste de dicts ``{family, total_hits, violations,
    sample_violation_urls}``. ``total_hits`` = nb hits du bot ; ``violations``
    = nb hits sur des URLs Disallow ; ``sample_violation_urls`` ≤ ``sample_size``.
    """
    if not db_exists(session_id):
        return []

    robots: RobotsTxt = parse_robots(robots_content)

    out: list[dict[str, Any]] = []
    for family in AI_FAMILIES:
        # url_path → hits, et compteur global
        rows = query(
            session_id,
            """
            SELECT url_path, COUNT(*) AS hits
            FROM log_hits
            WHERE bot_family = ?
            GROUP BY url_path
            """,
            (family,),
        )
        if not rows:
            continue
        allow, disallow = rules_for_family(robots, family)
        violations = 0
        sample: list[str] = []
        total_hits = 0
        for url_path, hits in rows:
            n = int(hits)
            total_hits += n
            if disallow and is_disallowed(url_path, allow=allow, disallow=disallow):
                violations += n
                if len(sample) < sample_size:
                    sample.append(url_path)
        out.append(
            {
                "family": family,
                "total_hits": total_hits,
                "violations": violations,
                "sample_violation_urls": sample,
            }
        )
    return out


# ---------------------------------------------------------------------------
# EXT-5 — score GEO/AEO.
# ---------------------------------------------------------------------------

# Familles "fetch" qui contribuent au score GEO (visibilité dans les
# réponses LLM en temps réel, vs training-only). Volontairement
# restreint : training-only (gptbot, claudebot, ccbot...) ne compte
# pas comme visibilité, c'est de la collecte data brute.
_GEO_VISIBILITY_FAMILIES: tuple[str, ...] = (
    "chatgpt_user",
    "oai_searchbot",
    "claude_user",
    "claude_web",
    "claude_searchbot",
    "perplexity_user",
)


def geo_score(session_id: str, *, top_urls: int = 10) -> dict[str, Any]:
    """Score GEO/AEO 0-100 — visibilité IA normalisée par crawl Googlebot.

    Formule : ``min(100, round(100 * geo_hits / max(googlebot_hits, 1)))``
    où geo_hits = somme des hits ChatGPT-User + OAI-SearchBot + Claude
    (user/web/searchbot) + Perplexity-User.

    Output :
        {
          "score": 42,
          "breakdown": {chatgpt_user, oai_searchbot, claude_web, perplexity_user, ...},
          "googlebot_baseline": 12500,
          "top_urls_geo": [{"url_path", "hits"}, ...]
        }
    """
    if not db_exists(session_id):
        return {
            "score": 0,
            "breakdown": dict.fromkeys(_GEO_VISIBILITY_FAMILIES, 0),
            "googlebot_baseline": 0,
            "top_urls_geo": [],
        }

    gb_row = query(
        session_id,
        "SELECT COUNT(*) FROM log_hits WHERE bot_family = 'googlebot'",
    )
    gb_hits = int(gb_row[0][0]) if gb_row else 0

    ph = _placeholders(len(_GEO_VISIBILITY_FAMILIES))
    breakdown_rows = query(
        session_id,
        f"""
        SELECT bot_family, COUNT(*) AS hits
        FROM log_hits
        WHERE bot_family IN ({ph})
        GROUP BY bot_family
        """,  # noqa: S608
        _GEO_VISIBILITY_FAMILIES,
    )
    breakdown = dict.fromkeys(_GEO_VISIBILITY_FAMILIES, 0)
    for family, hits in breakdown_rows:
        breakdown[family] = int(hits)
    geo_hits = sum(breakdown.values())

    score = 0
    if gb_hits > 0:
        score = min(100, round(100 * geo_hits / gb_hits))
    elif geo_hits > 0:
        # No Googlebot baseline but IA hits exist → score plafonne
        score = 100

    top_rows = query_dict(
        session_id,
        f"""
        SELECT url_path, COUNT(*) AS hits
        FROM log_hits
        WHERE bot_family IN ({ph})
        GROUP BY url_path
        ORDER BY hits DESC
        LIMIT ?
        """,  # noqa: S608
        (*_GEO_VISIBILITY_FAMILIES, top_urls),
    )

    return {
        "score": score,
        "breakdown": breakdown,
        "googlebot_baseline": gb_hits,
        "top_urls_geo": top_rows,
    }
