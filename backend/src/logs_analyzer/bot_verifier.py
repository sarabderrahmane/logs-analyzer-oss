"""Vérification d'authenticité des bots SEO + IA.

Pipeline :
1. UA classification : regex sur User-Agent pour identifier le bot revendiqué.
2. IP range match : pour Google/OpenAI/Perplexity, vérification dans les
   JSON CIDR ranges officiels (téléchargés daily, cachés).
3. Reverse DNS lazy : pour bots sans IP publique (Anthropic, Meta,
   Bytespider, Amazonbot…), procédure FCrDNS (reverse + forward DNS).
4. Cache : résultats stockés en DB Redis (24h TTL) pour éviter
   re-validation par hit.

Sources d'IP ranges (téléchargées en cron daily) :
- Google         : https://developers.google.com/static/crawling/ipranges/googlebot.json
- Google common  : .../common-crawlers.json
- Google special : .../special-crawlers.json
- OpenAI GPTBot  : https://openai.com/gptbot.json
- OpenAI Search  : https://openai.com/searchbot.json
- OpenAI ChatGPT : https://openai.com/chatgpt-user.json
- Perplexity     : https://www.perplexity.com/perplexitybot.json
- CCBot          : https://index.commoncrawl.org/ccbot.json
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import socket
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import structlog

log = structlog.get_logger()


# ============================================================================
# États de vérification (audit P1 — tri-valué)
# ============================================================================

# Un hit de bot est soit prouvé authentique, soit prouvé usurpé, soit
# indéterminé (timeout DNS, ranges non chargées, IP privée...). L'ancien
# couple de booléens (verified, spoofed) forçait l'indéterminé dans l'une
# des deux cases — un timeout DNS devenait « spoofed », faussant les KPI.
VERIFIED = "verified"
SPOOFED = "spoofed"
INCONCLUSIVE = "inconclusive"
NOT_APPLICABLE = "not_applicable"  # human / unknown : rien à vérifier


@dataclass(frozen=True)
class VerificationResult:
    """Résultat complet d'une vérification (UA, IP).

    - ``status`` : verified | spoofed | inconclusive | not_applicable.
    - ``reason`` : code machine expliquant le statut (``ip_in_official_range``,
      ``dns_timeout``, ``ptr_domain_mismatch``...).
    - ``source`` : méthode qui a tranché — ``ip_range`` | ``fcrdns`` | ``none``.
    """

    family: str
    subtype: str
    status: str = NOT_APPLICABLE
    reason: str = ""
    source: str = "none"

    @property
    def verified(self) -> bool:
        return self.status == VERIFIED

    @property
    def spoofed(self) -> bool:
        return self.status == SPOOFED


# ============================================================================
# UA classification
# ============================================================================

# Source : Google + iPullRank + nohacks.co + Cloudflare
# Ordre important : on teste les UA spécifiques avant les génériques.
_UA_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    # Google (familles)
    # Smartphone : 'Mobile' apparaît avant 'Googlebot' dans le UA Android,
    # ou 'Smartphone' dans certains UA legacy.
    (
        "googlebot",
        "smartphone",
        re.compile(
            r"Mobile.*Googlebot|Googlebot.*Mobile|Googlebot.*Smartphone",
            re.I,
        ),
    ),
    ("googlebot", "image", re.compile(r"Googlebot-Image", re.I)),
    ("googlebot", "video", re.compile(r"Googlebot-Video", re.I)),
    ("googlebot", "news", re.compile(r"Googlebot-News", re.I)),
    ("googlebot", "desktop", re.compile(r"Googlebot/", re.I)),
    ("google_other", "adsbot", re.compile(r"AdsBot-Google", re.I)),
    ("google_other", "inspectiontool", re.compile(r"Google-InspectionTool", re.I)),
    ("google_extended", "training", re.compile(r"Google-Extended", re.I)),
    # Microsoft / autres SE
    ("bingbot", "default", re.compile(r"\bbingbot/", re.I)),
    ("bingbot", "preview", re.compile(r"BingPreview", re.I)),
    ("duckduckbot", "default", re.compile(r"DuckDuckBot|duckduckgo-favicons-bot", re.I)),
    ("yandexbot", "default", re.compile(r"YandexBot", re.I)),
    ("baiduspider", "default", re.compile(r"Baiduspider", re.I)),
    # OpenAI
    ("oai_searchbot", "search", re.compile(r"OAI-SearchBot", re.I)),
    ("chatgpt_user", "fetch", re.compile(r"ChatGPT-User", re.I)),
    ("gptbot", "training", re.compile(r"GPTBot", re.I)),
    # Anthropic
    ("claude_searchbot", "search", re.compile(r"Claude-SearchBot", re.I)),
    ("claude_user", "fetch", re.compile(r"Claude-User", re.I)),
    ("claude_web", "fetch", re.compile(r"Claude-Web", re.I)),
    ("claudebot", "training", re.compile(r"ClaudeBot|anthropic-ai", re.I)),
    # Perplexity
    ("perplexity_user", "fetch", re.compile(r"Perplexity-User", re.I)),
    ("perplexitybot", "default", re.compile(r"PerplexityBot", re.I)),
    # Apple
    ("applebot_extended", "training", re.compile(r"Applebot-Extended", re.I)),
    ("applebot", "default", re.compile(r"Applebot", re.I)),
    # Common Crawl
    ("ccbot", "training", re.compile(r"CCBot", re.I)),
    # Meta
    ("meta_externalagent", "default", re.compile(r"meta-externalagent", re.I)),
    ("facebookbot", "default", re.compile(r"FacebookBot|facebookexternalhit", re.I)),
    # Amazon / ByteDance / autres
    ("amazonbot", "default", re.compile(r"Amazonbot", re.I)),
    ("bytespider", "default", re.compile(r"Bytespider", re.I)),
    ("mistralai", "default", re.compile(r"MistralAI-User", re.I)),
    ("duckassistbot", "default", re.compile(r"DuckAssistBot", re.I)),
    # SEO concurrents (informatif)
    ("ahrefsbot", "default", re.compile(r"AhrefsBot", re.I)),
    ("semrushbot", "default", re.compile(r"SemrushBot", re.I)),
    ("mj12bot", "default", re.compile(r"MJ12bot", re.I)),
]


def classify_user_agent(ua: str) -> tuple[str, str]:
    """Retourne (bot_family, bot_subtype) depuis un User-Agent.

    Si aucun bot connu détecté → ('human', '') si UA ressemble à un browser,
    sinon ('unknown', '').
    """
    if not ua:
        return ("unknown", "")
    for family, subtype, pattern in _UA_PATTERNS:
        if pattern.search(ua):
            return (family, subtype)
    # Heuristique humain : présence de Mozilla + pas "bot|spider|crawler"
    ua_low = ua.lower()
    if "mozilla" in ua_low and not any(
        kw in ua_low for kw in ("bot", "spider", "crawler", "scraper")
    ):
        return ("human", "")
    return ("unknown", "")


# ============================================================================
# IP ranges store
# ============================================================================


# URL → operator (bot family hint)
IP_RANGE_SOURCES: dict[str, list[str]] = {
    "google": [
        # Toutes les IPs Google (englobant Googlebot)
        "https://www.gstatic.com/ipranges/goog.json",
        # Special crawlers (AdsBot, Mobile, etc.)
        "https://developers.google.com/static/crawling/ipranges/special-crawlers.json",
        # User-triggered fetchers
        "https://developers.google.com/static/crawling/ipranges/user-triggered-fetchers-google.json",
    ],
    "openai": [
        "https://openai.com/gptbot.json",
        "https://openai.com/searchbot.json",
        "https://openai.com/chatgpt-user.json",
    ],
    "perplexity": [
        "https://www.perplexity.ai/perplexitybot.json",
        "https://www.perplexity.ai/perplexity-user.json",
    ],
    "ccbot": [
        "https://index.commoncrawl.org/ccbot.json",
    ],
}


# Mapping operator → bot families considérées "valides"
_OPERATOR_FAMILIES: dict[str, set[str]] = {
    "google": {"googlebot", "google_other", "google_extended"},
    "openai": {"gptbot", "oai_searchbot", "chatgpt_user"},
    "perplexity": {"perplexitybot", "perplexity_user"},
    "ccbot": {"ccbot"},
}

# Reverse map famille → opérateur qui publie ses CIDR.
_FAMILY_TO_OPERATOR: dict[str, str] = {
    fam: op for op, fams in _OPERATOR_FAMILIES.items() for fam in fams
}


@dataclass
class IpRangeStore:
    """Stocke les CIDR ranges téléchargés et fait du lookup O(networks)."""

    ranges_by_operator: dict[str, list[ipaddress.IPv4Network | ipaddress.IPv6Network]] = field(
        default_factory=dict
    )
    last_refresh: dict[str, float] = field(default_factory=dict)

    def add_ranges(self, operator: str, cidrs: list[str]) -> None:
        nets: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
        for c in cidrs:
            try:
                nets.append(ipaddress.ip_network(c, strict=False))
            except ValueError:
                continue
        self.ranges_by_operator[operator] = nets

    def operator_for_ip(self, ip_str: str) -> str | None:
        """Retourne le 1er opérateur dont une range contient cette IP."""
        if not ip_str:
            return None
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            return None
        for op, nets in self.ranges_by_operator.items():
            for net in nets:
                # Évite les comparaisons IPv4 vs IPv6
                same_family = (
                    isinstance(ip, ipaddress.IPv4Address) and isinstance(net, ipaddress.IPv4Network)
                ) or (
                    isinstance(ip, ipaddress.IPv6Address) and isinstance(net, ipaddress.IPv6Network)
                )
                if same_family and ip in net:
                    return op
        return None


def _extract_cidrs_from_payload(payload: dict[str, Any]) -> list[str]:
    """Extrait les CIDR depuis un JSON Google/OpenAI/Perplexity.

    Format Google :
      {"creationTime": "...", "prefixes": [{"ipv4Prefix": "..."}, {"ipv6Prefix": "..."}]}
    Format OpenAI/Perplexity (similaire).
    """
    cidrs: list[str] = []
    prefixes = payload.get("prefixes") or []
    for p in prefixes:
        if not isinstance(p, dict):
            continue
        v4 = p.get("ipv4Prefix")
        v6 = p.get("ipv6Prefix")
        if v4:
            cidrs.append(v4)
        if v6:
            cidrs.append(v6)
    return cidrs


async def fetch_ip_ranges(
    sources: dict[str, list[str]] | None = None,
    *,
    timeout: float = 10.0,  # noqa: ASYNC109 — transmis à httpx, pas un override de coroutine timeout
) -> IpRangeStore:
    """Télécharge tous les JSON IP ranges et construit un IpRangeStore."""
    sources = sources or IP_RANGE_SOURCES
    store = IpRangeStore()
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        for operator, urls in sources.items():
            all_cidrs: list[str] = []
            for url in urls:
                try:
                    resp = await client.get(url)
                    resp.raise_for_status()
                    payload = resp.json()
                except (httpx.HTTPError, json.JSONDecodeError) as exc:
                    log.warning(
                        "logs.ip_ranges_fetch_failed",
                        operator=operator,
                        url=url,
                        error=str(exc),
                    )
                    continue
                all_cidrs.extend(_extract_cidrs_from_payload(payload))
            if all_cidrs:
                store.add_ranges(operator, all_cidrs)
                log.info(
                    "logs.ip_ranges_loaded",
                    operator=operator,
                    cidrs=len(all_cidrs),
                )
    return store


def load_ip_ranges_from_cache(cache_dir: Path) -> IpRangeStore:
    """Charge les JSON cachés sur disque (pour mode offline / tests)."""
    store = IpRangeStore()
    if not cache_dir.exists():
        return store
    for operator in IP_RANGE_SOURCES:
        op_file = cache_dir / f"{operator}.json"
        if not op_file.exists():
            continue
        try:
            with op_file.open("r", encoding="utf-8") as f:
                payload = json.load(f)
            cidrs = _extract_cidrs_from_payload(payload)
            store.add_ranges(operator, cidrs)
        except (OSError, json.JSONDecodeError) as exc:
            log.warning(
                "logs.ip_ranges_cache_failed",
                operator=operator,
                error=str(exc),
            )
    return store


# ============================================================================
# Reverse DNS (FCrDNS)
# ============================================================================


_FCRDNS_DOMAINS: dict[str, set[str]] = {
    # Bots avec IP ranges publiés MAIS avec hostname FCrDNS canonique aussi
    # (utile en fallback si IP range cache vide).
    "googlebot": {"googlebot.com", "google.com", "googleusercontent.com"},
    # Bots SANS IP range public — FCrDNS est la seule source d'authenticité.
    "bingbot": {"search.msn.com"},
    "yandexbot": {"yandex.ru", "yandex.net", "yandex.com"},
    "duckduckbot": {"duckduckgo.com"},
    "baiduspider": {"baidu.com", "baidu.jp"},
    "amazonbot": {"crawl.amazonbot.amazon", "amazonbot.amazon"},
    "applebot": {"applebot.apple.com"},
    "applebot_extended": {"applebot.apple.com"},
    "claudebot": {"anthropic.com"},
    "claude_user": {"anthropic.com"},
    "claude_web": {"anthropic.com"},
    "claude_searchbot": {"anthropic.com"},
    "facebookbot": {"fbsbx.com", "facebook.com"},
    "meta_externalagent": {"facebook.com", "fbsbx.com"},
    "bytespider": {"bytedance.com"},
}


def fcrdns_supported_families() -> set[str]:
    """Familles de bots éligibles à FCrDNS (T-B-08)."""
    return set(_FCRDNS_DOMAINS.keys())


async def reverse_dns_detailed(
    ip: str,
    *,
    timeout: float = 3.0,  # noqa: ASYNC109 — passé à asyncio.wait_for
) -> tuple[str | None, str]:
    """Reverse DNS d'une IP. Retourne ``(hostname, error_kind)``.

    ``error_kind`` distingue les échecs *définitifs* des échecs *infra*
    (audit P1 — tri-valué) :
    - ``""`` : lookup OK, hostname présent.
    - ``"nxdomain"`` : pas de PTR — signal fort de spoof pour un bot dont
      l'opérateur garantit un PTR (Googlebot, Bingbot...).
    - ``"dns_error"`` / ``"timeout"`` : problème réseau/résolveur — absence
      de signal, ne doit PAS être interprété comme du spoofing.
    """

    def _blocking() -> tuple[str | None, str]:
        try:
            host, _, _ = socket.gethostbyaddr(ip)
            return (host, "")
        except socket.herror:
            return (None, "nxdomain")
        except (socket.gaierror, OSError):
            return (None, "dns_error")

    try:
        return await asyncio.wait_for(asyncio.to_thread(_blocking), timeout=timeout)
    except (TimeoutError, OSError):
        return (None, "timeout")


async def reverse_dns(
    ip: str,
    *,
    timeout: float = 3.0,  # noqa: ASYNC109 — passé à asyncio.wait_for
) -> str | None:
    """Reverse DNS d'une IP. Retourne le hostname ou None (compat)."""
    host, _ = await reverse_dns_detailed(ip, timeout=timeout)
    return host


async def forward_dns(
    host: str,
    *,
    timeout: float = 3.0,  # noqa: ASYNC109 — passé à asyncio.wait_for
) -> set[str]:
    """Forward DNS d'un hostname. Retourne l'ensemble des IPs."""

    def _blocking() -> set[str]:
        try:
            return {str(info[4][0]) for info in socket.getaddrinfo(host, None)}
        except (socket.gaierror, OSError):
            return set()

    try:
        return await asyncio.wait_for(asyncio.to_thread(_blocking), timeout=timeout)
    except (TimeoutError, OSError):
        return set()


async def fcrdns_check_detailed(ip: str, expected_domains: set[str]) -> tuple[str, str]:
    """Procédure FCrDNS officielle Google, résultat tri-valué.

    1. Reverse DNS de l'IP → hostname
    2. Hostname doit se terminer par un domaine attendu
    3. Forward DNS du hostname → set d'IPs
    4. L'IP de départ doit être dans ce set

    Retourne ``(status, reason)`` où status ∈ {verified, spoofed,
    inconclusive}. Un timeout/erreur réseau DNS produit ``inconclusive``,
    plus jamais ``spoofed`` (audit P1).
    """
    hostname, err = await reverse_dns_detailed(ip)
    if hostname is None:
        if err == "nxdomain":
            # L'opérateur revendiqué garantit un PTR → absence = usurpation.
            return (SPOOFED, "ptr_record_missing")
        return (INCONCLUSIVE, f"reverse_dns_{err}")
    hostname_low = hostname.lower().rstrip(".")
    if not any(hostname_low.endswith(d) for d in expected_domains):
        return (SPOOFED, "ptr_domain_mismatch")
    forward_ips = await forward_dns(hostname)
    if not forward_ips:
        # NXDOMAIN et erreur réseau sont indistincts ici ; un PTR qui matche
        # déjà le domaine officiel rend l'usurpation improbable → prudence.
        return (INCONCLUSIVE, "forward_dns_failed")
    if ip in forward_ips:
        return (VERIFIED, "fcrdns_ok")
    return (SPOOFED, "forward_ip_mismatch")


async def fcrdns_check(ip: str, expected_domains: set[str]) -> bool:
    """Compat booléenne : True seulement si FCrDNS *prouve* l'authenticité."""
    status, _ = await fcrdns_check_detailed(ip, expected_domains)
    return status == VERIFIED


def _is_internal_ip(client_ip: str) -> bool:
    """``True`` si l'IP est RFC1918 / loopback / link-local / unique-local.

    Utilisé par :meth:`BotVerifier.verify_sync` : quand un nginx tourne
    derrière un reverse-proxy interne qui ne propage pas le X-Forwarded-For,
    le ``client_ip`` du log est l'IP du proxy (172.18.0.x dans docker
    compose, 10.x dans certains VPC, etc.). On ne peut pas faire de
    vérification IP range côté Google/etc — mais c'est une *absence de
    signal*, pas un signal de fraude.
    """
    try:
        ip = ipaddress.ip_address(client_ip)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local


# ============================================================================
# Bot verifier — orchestrateur principal
# ============================================================================


@dataclass
class BotVerifier:
    """Vérifie l'authenticité d'un (UA, IP) en combinant IP ranges + DNS."""

    ip_store: IpRangeStore
    dns_cache: dict[str, str | None] = field(default_factory=dict)
    fcrdns_cache: dict[tuple[str, str], tuple[str, str]] = field(default_factory=dict)

    def verify_sync(self, *, user_agent: str, client_ip: str) -> VerificationResult:
        """Vérification synchrone (sans DNS lookup, IP ranges only).

        Retourne un :class:`VerificationResult` tri-valué (audit P1).

        Cas particulier : si ``client_ip`` est privée / loopback / link-local
        (cas typique d'un nginx derrière un reverse-proxy interne qui ne
        propage pas X-Forwarded-For), on ne PEUT PAS vérifier l'identité
        Googlebot/etc via IP ranges — mais on ne peut pas non plus affirmer
        que c'est du spoofing → ``inconclusive``. Sans cette branche, 99%
        des sessions d'audit derrière un proxy étaient marquées spoofed=True
        à tort, et chutaient à 0 dans les endpoints qui filtrent
        ``bot_spoofed=FALSE`` (rapport user 2026-05-25 sur dataset client réel
        Cars : 2 563 Googlebot UA → 0 verified, 0 SEO-utile).
        """
        family, subtype = classify_user_agent(user_agent)

        if family in ("human", "unknown"):
            return VerificationResult(family, subtype, NOT_APPLICABLE, "not_a_claimed_bot")

        if _is_internal_ip(client_ip):
            # Reverse-proxy / loopback : on garde la classification UA mais
            # on ne se prononce ni dans un sens ni dans l'autre sur l'IP.
            return VerificationResult(family, subtype, INCONCLUSIVE, "private_or_internal_ip")

        # Match IP range si l'opérateur publie ses CIDR
        op_ip = self.ip_store.operator_for_ip(client_ip)
        if op_ip is not None:
            allowed_families = _OPERATOR_FAMILIES.get(op_ip, set())
            if family in allowed_families:
                return VerificationResult(
                    family, subtype, VERIFIED, "ip_in_official_range", "ip_range"
                )
            # IP d'un opérateur connu mais UA d'un autre → usurpation.
            return VerificationResult(family, subtype, SPOOFED, "ip_operator_mismatch", "ip_range")

        expected_op = _FAMILY_TO_OPERATOR.get(family)
        if expected_op is not None:
            if self.ip_store.ranges_by_operator.get(expected_op):
                # L'opérateur publie ses CIDR, on les a, l'IP n'y est pas.
                return VerificationResult(
                    family, subtype, SPOOFED, "ip_not_in_published_ranges", "ip_range"
                )
            # Ranges pas (encore) chargées — offline, fetch échoué, cache
            # vide. Absence de signal ≠ preuve de spoof (audit P1 : avant,
            # un store vide marquait 100% des Googlebot spoofed).
            return VerificationResult(family, subtype, INCONCLUSIVE, "ip_ranges_unavailable")

        # Bot connu sans IP range publié (Anthropic, Meta, etc.) → seul
        # FCrDNS (async, cf. verify_async) peut trancher.
        return VerificationResult(family, subtype, INCONCLUSIVE, "fcrdns_pending")

    async def verify_async(self, *, user_agent: str, client_ip: str) -> VerificationResult:
        """Vérification complète avec FCrDNS pour bots sans IP range."""
        res = self.verify_sync(user_agent=user_agent, client_ip=client_ip)
        if res.status != INCONCLUSIVE or res.reason != "fcrdns_pending":
            return res

        domains = _FCRDNS_DOMAINS.get(res.family)
        if not domains:
            return res

        cache_key = (client_ip, res.family)
        cached = self.fcrdns_cache.get(cache_key)
        if cached is None:
            cached = await fcrdns_check_detailed(client_ip, domains)
            self.fcrdns_cache[cache_key] = cached
        status, reason = cached
        return VerificationResult(res.family, res.subtype, status, reason, "fcrdns")


def is_search_bot(family: str) -> bool:
    """True si le bot pèse sur le 'budget crawl SEO' (Googlebot, Bing, etc.)."""
    return family in {"googlebot", "bingbot", "duckduckbot", "yandexbot", "baiduspider"}


# Familles des écosystèmes IA (training ou fetch). Source de vérité unique :
# consommée par is_ai_bot(), l'ingester et les agrégats SQL de session
# (storage.session_hit_stats) — ne pas dupliquer cette liste en dur ailleurs.
AI_BOT_FAMILIES: frozenset[str] = frozenset(
    {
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
        "facebookbot",
        "amazonbot",
        "bytespider",
        "mistralai",
        "duckassistbot",
    }
)


def is_ai_bot(family: str) -> bool:
    """True si bot des écosystèmes IA (training ou fetch)."""
    return family in AI_BOT_FAMILIES
