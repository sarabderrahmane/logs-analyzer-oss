"""T-B-11 / Phase 3.4 — Rate limiting par IP, distribuable via Redis.

Deux backends :
- **Redis** (``rate_limit_redis_url`` non vide) : compteur fenêtre fixe
  ``INCR`` + ``EXPIRE`` partagé entre tous les workers gunicorn / pods.
  C'est le mode attendu en production (le compose prod lance 4 workers :
  un bucket mémoire par process multiplierait les quotas par 4).
  Si Redis devient injoignable, on **fail-open** vers le bucket mémoire
  (avec un warning) plutôt que de bloquer toute l'API.
- **Mémoire** (défaut) : token bucket par process, refill linéaire
  ``capacity`` tokens / 60 s. Suffisant en dev / CI mono-worker.

Résolution de l'IP cliente (anti-contournement, audit P1) :
``X-Forwarded-For`` n'est honoré que si le pair TCP direct appartient à
``trusted_proxies`` (liste de CIDRs). Dans ce cas on prend le premier hop
**non-trusted en partant de la droite** — un client qui envoie son propre
``X-Forwarded-For: 1.2.3.4`` derrière un proxy qui *appende* la vraie IP
ne peut donc pas s'attribuer un bucket arbitraire.

5 buckets distincts : read (GET), write (POST/PUT/PATCH/DELETE), upload
(POST */upload), upload_chunk (protocole résumable */uploads*), sql
(POST */sql). Header ``Retry-After`` sur 429.
Skipped si ``rate_limit_enabled=False`` (CI / mode dev).
"""

from __future__ import annotations

import ipaddress
import time
from dataclasses import dataclass, field
from functools import lru_cache
from threading import Lock

import structlog
from fastapi.responses import JSONResponse
from redis import asyncio as redis_async
from redis.exceptions import RedisError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from logs_analyzer.config import get_settings
from logs_analyzer.middleware.auth import _is_public

log = structlog.get_logger()


# ---------------------------------------------------------------------------
# Backend mémoire (token bucket par process)
# ---------------------------------------------------------------------------


@dataclass
class _Bucket:
    capacity: int
    remaining: float
    last_refill: float


@dataclass
class _LimiterState:
    buckets: dict[tuple[str, str], _Bucket] = field(default_factory=dict)
    lock: Lock = field(default_factory=Lock)


_STATE = _LimiterState()

# Client Redis process-wide, lazily créé depuis les settings.
_REDIS_CLIENT: redis_async.Redis | None = None
_REDIS_URL_USED: str = ""

_REDIS_WINDOW_S = 60


def _classify(path: str, method: str) -> str:
    if path.endswith("/upload"):
        return "upload"
    # Upload résumable (api/uploads_resumable.py) : intent POST, chunks PUT,
    # complete/cancel. ~90 PUT pour 723 Mo — le bucket ``write`` les tuait
    # (« chunk 429 ») ; quota dédié dimensionné pour le débit par chunks.
    if "/uploads" in path and method in {"POST", "PUT", "DELETE"}:
        return "upload_chunk"
    # SQL Explorer : quota dédié, plus restrictif. Une query peut tenir le
    # timeout DuckDB (30s default) et bloquer une connexion exclusive.
    if path.endswith("/sql") and method == "POST":
        return "sql"
    if method in {"POST", "PUT", "PATCH", "DELETE"}:
        return "write"
    return "read"


def _capacity(category: str) -> int:
    s = get_settings()
    return {
        "read": s.rate_limit_read_per_minute,
        "write": s.rate_limit_write_per_minute,
        "upload": s.rate_limit_upload_per_minute,
        "upload_chunk": s.rate_limit_upload_chunk_per_minute,
        "sql": s.rate_limit_sql_per_minute,
    }[category]


def _refill_and_take(ip: str, category: str) -> tuple[bool, int]:
    """Backend mémoire : consomme 1 token. Retourne (allowed, retry_after_sec)."""
    capacity = _capacity(category)
    now = time.monotonic()
    key = (ip, category)
    with _STATE.lock:
        bucket = _STATE.buckets.get(key)
        if bucket is None:
            bucket = _Bucket(capacity=capacity, remaining=capacity - 1, last_refill=now)
            _STATE.buckets[key] = bucket
            return True, 0
        # Refill linéaire : (capacity tokens / 60s) * elapsed
        elapsed = now - bucket.last_refill
        refill = elapsed * (capacity / 60.0)
        bucket.remaining = min(capacity, bucket.remaining + refill)
        bucket.last_refill = now
        if bucket.remaining >= 1.0:
            bucket.remaining -= 1.0
            return True, 0
        # Calcul du temps avant 1 token disponible
        deficit = 1.0 - bucket.remaining
        retry_after = max(1, int(deficit * 60.0 / capacity) + 1)
        return False, retry_after


# ---------------------------------------------------------------------------
# Backend Redis (fenêtre fixe, partagée entre workers)
# ---------------------------------------------------------------------------


def _get_redis() -> redis_async.Redis | None:
    """Client Redis singleton. None si ``rate_limit_redis_url`` est vide."""
    global _REDIS_CLIENT, _REDIS_URL_USED
    url = get_settings().rate_limit_redis_url.strip()
    if not url:
        return None
    if _REDIS_CLIENT is None or url != _REDIS_URL_USED:
        _REDIS_CLIENT = redis_async.Redis.from_url(
            url,
            socket_timeout=1.0,
            socket_connect_timeout=1.0,
        )
        _REDIS_URL_USED = url
    return _REDIS_CLIENT


async def _take_redis(ip: str, category: str) -> tuple[bool, int] | None:
    """Backend Redis : compteur fenêtre fixe de 60 s.

    Retourne ``None`` si Redis n'est pas configuré ou injoignable — le
    caller bascule alors sur le bucket mémoire (fail-open contrôlé :
    mieux vaut un quota par-worker qu'une API entièrement bloquée).
    """
    client = _get_redis()
    if client is None:
        return None
    capacity = _capacity(category)
    now = int(time.time())
    window_start = now - (now % _REDIS_WINDOW_S)
    key = f"ratelimit:{category}:{ip}:{window_start}"
    try:
        count = await client.incr(key)
        if count == 1:
            # 2 fenêtres de marge : la clé disparaît toute seule.
            await client.expire(key, _REDIS_WINDOW_S * 2)
    except (RedisError, OSError) as exc:
        log.warning(
            "rate_limit.redis_unavailable",
            error=str(exc),
            action="fallback_to_memory_bucket",
        )
        return None
    if count <= capacity:
        return True, 0
    return False, max(1, window_start + _REDIS_WINDOW_S - now)


# ---------------------------------------------------------------------------
# Résolution IP cliente (proxies de confiance)
# ---------------------------------------------------------------------------


@lru_cache(maxsize=4)
def _parse_trusted_networks(
    cidrs: tuple[str, ...],
) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    nets: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for c in cidrs:
        try:
            nets.append(ipaddress.ip_network(c.strip(), strict=False))
        except ValueError:
            log.warning("rate_limit.invalid_trusted_proxy_cidr", cidr=c)
    return tuple(nets)


def _is_trusted(ip_str: str) -> bool:
    nets = _parse_trusted_networks(tuple(get_settings().trusted_proxies))
    if not nets:
        return False
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return any(
        ip.version == net.version and ip in net  # évite IPv4 in IPv6Network
        for net in nets
    )


def _client_ip(scope: Scope) -> str:
    """IP cliente réelle, X-Forwarded-For honoré seulement via proxy trusted."""
    client = scope.get("client") or ("unknown", 0)
    peer = client[0] if client else "unknown"
    if not _is_trusted(peer):
        # Connexion directe (ou proxy inconnu) : le header XFF est une
        # déclaration du client, on l'ignore.
        return peer
    headers: dict[bytes, bytes] = dict(scope.get("headers") or [])
    xff = headers.get(b"x-forwarded-for", b"").decode("latin-1", errors="replace")
    hops = [h.strip() for h in xff.split(",") if h.strip()]
    if not hops:
        return peer
    # Droite → gauche : on saute les proxies de confiance, la première IP
    # non-trusted est le client réel. Si toute la chaîne est trusted
    # (trafic interne), on garde le hop le plus à gauche.
    for hop in reversed(hops):
        if not _is_trusted(hop):
            return hop
    return hops[0]


def reset_state() -> None:
    """Réinitialise les stores (utilisé en tests)."""
    global _REDIS_CLIENT, _REDIS_URL_USED
    with _STATE.lock:
        _STATE.buckets.clear()
    _REDIS_CLIENT = None
    _REDIS_URL_USED = ""
    _parse_trusted_networks.cache_clear()


# ---------------------------------------------------------------------------
# Middleware ASGI
# ---------------------------------------------------------------------------


class RateLimitMiddleware:
    """ASGI middleware. Doit être ajouté APRÈS ApiKeyMiddleware."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        settings = get_settings()
        if not settings.rate_limit_enabled:
            await self.app(scope, receive, send)
            return

        path: str = scope.get("path", "")
        if _is_public(path):
            await self.app(scope, receive, send)
            return

        method: str = scope.get("method", "GET")
        category = _classify(path, method)
        ip = _client_ip(scope)

        result = await _take_redis(ip, category)
        if result is None:
            result = _refill_and_take(ip, category)
        allowed, retry_after = result
        if allowed:
            await self.app(scope, receive, send)
            return

        log.info(
            "rate_limit.exceeded",
            ip=ip,
            category=category,
            path=path,
            retry_after=retry_after,
        )
        response = JSONResponse(
            {"detail": (f"rate limit exceeded for {category} ({_capacity(category)}/min)")},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )
        await response(
            scope={"type": "http"},
            receive=_empty_request,
            send=send,
        )


async def _empty_request() -> Message:
    return {"type": "http.request"}
