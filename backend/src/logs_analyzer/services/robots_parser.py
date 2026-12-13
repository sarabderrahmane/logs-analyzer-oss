"""T-B-27 — Parser robots.txt (extraction `Sitemap:` + directives bot).

Étendu en T-B-40 pour vérifier la conformité IA (Allow/Disallow par
User-agent). Pour l'instant V1 expose :

- :func:`extract_sitemap_urls(content)` → liste des URLs déclarées
  via ``Sitemap:``. Insensible à la casse, retire les BOM/espaces.
- :func:`parse_robots(content)` → structure ``RobotsTxt`` avec les
  groupes ``User-agent`` + leurs ``Allow`` / ``Disallow`` (utile pour
  T-B-40, déjà préparé ici).

Volontairement permissif : ne lève pas en cas de ligne malformée,
ignore juste la ligne (un robots.txt très tolérant est la norme).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RobotsGroup:
    """Un groupe ``User-agent: X`` avec ses règles."""

    user_agents: list[str] = field(default_factory=list)
    allow: list[str] = field(default_factory=list)
    disallow: list[str] = field(default_factory=list)


@dataclass
class RobotsTxt:
    """Représentation parsée d'un robots.txt."""

    sitemaps: list[str] = field(default_factory=list)
    groups: list[RobotsGroup] = field(default_factory=list)


def _strip_comment(line: str) -> str:
    """Retire un éventuel commentaire en fin de ligne (`# ...`)."""
    idx = line.find("#")
    return line if idx < 0 else line[:idx]


def parse_robots(content: str) -> RobotsTxt:
    """Parse un robots.txt en gardant les directives qui nous intéressent.

    Tolère :
    - BOM en tête,
    - lignes vides / commentaires,
    - casse arbitraire des directives,
    - groupes consécutifs ``User-agent`` (cumulés sur le même groupe).
    """
    result = RobotsTxt()
    current: RobotsGroup | None = None
    last_was_user_agent = False

    for raw in content.splitlines():
        line = _strip_comment(raw).strip().lstrip("﻿")
        if not line:
            continue
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        directive = key.strip().lower()
        val = value.strip()
        if not val:
            continue
        if directive == "sitemap":
            result.sitemaps.append(val)
            last_was_user_agent = False
            continue
        if directive == "user-agent":
            if current is None or not last_was_user_agent:
                current = RobotsGroup()
                result.groups.append(current)
            current.user_agents.append(val)
            last_was_user_agent = True
            continue
        if directive in ("allow", "disallow"):
            if current is None:
                current = RobotsGroup()
                current.user_agents.append("*")
                result.groups.append(current)
            if directive == "allow":
                current.allow.append(val)
            else:
                current.disallow.append(val)
            last_was_user_agent = False
            continue
        # Autres directives (Crawl-delay, Host…) ignorées en V1.
        last_was_user_agent = False

    return result


def extract_sitemap_urls(content: str) -> list[str]:
    """Helper : ne retient que la liste des sitemaps déclarés."""
    return parse_robots(content).sitemaps


# ---------------------------------------------------------------------------
# T-B-40 — bot rules : pour chaque famille IA, calcul des Allow/Disallow
# applicables (en mergeant les règles ``User-agent: *`` puis celles
# spécifiques au bot).
# ---------------------------------------------------------------------------


# Mapping bot family canonique → tokens User-agent qui le ciblent
# (correspondance case-insensitive). Une famille peut être ciblée par
# plusieurs tokens (ex. claude_user via "Claude-User").
_FAMILY_UA_TOKENS: dict[str, tuple[str, ...]] = {
    "gptbot": ("GPTBot",),
    "oai_searchbot": ("OAI-SearchBot",),
    "chatgpt_user": ("ChatGPT-User",),
    "claudebot": ("ClaudeBot", "anthropic-ai"),
    "claude_user": ("Claude-User",),
    "claude_web": ("Claude-Web",),
    "claude_searchbot": ("Claude-SearchBot",),
    "perplexitybot": ("PerplexityBot",),
    "perplexity_user": ("Perplexity-User",),
    "applebot_extended": ("Applebot-Extended",),
    "google_extended": ("Google-Extended",),
    "ccbot": ("CCBot",),
    "meta_externalagent": ("meta-externalagent",),
    "bytespider": ("Bytespider",),
    "mistralai": ("MistralAI-User",),
}


def rules_for_family(robots: RobotsTxt, family: str) -> tuple[list[str], list[str]]:
    """Retourne ``(allow, disallow)`` qui s'appliquent à la famille IA donnée.

    Stratégie : on récupère toutes les directives des groupes dont au moins
    un User-agent ∈ tokens famille **OU** un User-agent ``*``. Les directives
    sont concatenées brutes ; il revient au caller (matcher) d'évaluer la
    spécificité (le groupe le plus précis gagne en pratique, mais comme on
    ne fait que vérifier les violations, on se contente du filtre union).
    """
    tokens = _FAMILY_UA_TOKENS.get(family, ())
    tokens_low = {t.lower() for t in tokens}
    allow: list[str] = []
    disallow: list[str] = []
    for grp in robots.groups:
        ua_lows = {ua.lower() for ua in grp.user_agents}
        if ua_lows & tokens_low or "*" in ua_lows:
            allow.extend(grp.allow)
            disallow.extend(grp.disallow)
    return allow, disallow


def is_disallowed(url_path: str, *, allow: list[str], disallow: list[str]) -> bool:
    """Implémentation simplifiée du matcher robots.txt.

    - Une règle ``Disallow: /path`` matche si url_path commence par /path.
    - ``Allow:`` peut renverser, et la règle la plus longue gagne (RFC 9309
      §2.2.2 — ``most specific match wins``).
    - ``Disallow:`` vide est traité comme "tout autoriser" (no-op).
    """
    best_match_len = -1
    best_decision = False  # False = allowed (default)
    for path in disallow:
        if not path:
            continue
        if url_path.startswith(path) and len(path) > best_match_len:
            best_match_len = len(path)
            best_decision = True
    for path in allow:
        if not path:
            continue
        if url_path.startswith(path) and len(path) > best_match_len:
            best_match_len = len(path)
            best_decision = False
    return best_decision
