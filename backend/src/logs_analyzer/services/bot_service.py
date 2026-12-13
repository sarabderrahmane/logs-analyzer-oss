"""T-B-55 — Bot verifier service stateful (singleton + cache LRU + metrics).

Phase 4 promotion : ``BotVerifier`` devient un singleton process-level
avec un cache LRU sur ``(user_agent, client_ip)``. Permet d'éliminer la
re-verification linéaire pendant l'ingest (millions de hits → réduction
typique de 95% du coût bot_verify).

Métriques Prometheus exposées :
- ``bot_verify_cache_hits_total{result}``
- ``bot_verify_cache_misses_total``

L'API publique reste compatible avec :class:`logs_analyzer.bot_verifier.BotVerifier`
pour les call-sites existants, mais ajoute :func:`verify_cached`.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass

from prometheus_client import Counter

from logs_analyzer.bot_verifier import BotVerifier, IpRangeStore, VerificationResult
from logs_analyzer.observability.metrics import REGISTRY
from logs_analyzer.services.ip_ranges_service import get_service

_DEFAULT_MAX = 100_000

bot_verify_cache_hits_total = Counter(
    "bot_verify_cache_hits_total",
    "Cache hits du bot_service (T-B-55).",
    labelnames=["result"],  # verified / spoofed / inconclusive / not_applicable
    registry=REGISTRY,
)
bot_verify_cache_misses_total = Counter(
    "bot_verify_cache_misses_total",
    "Cache misses du bot_service (résolution IP/UA effectuée).",
    registry=REGISTRY,
)


@dataclass
class _LRUCache:
    """LRU bornée et thread-safe (OrderedDict)."""

    max_size: int = _DEFAULT_MAX

    def __post_init__(self) -> None:
        self._data: OrderedDict[tuple[str, str], VerificationResult] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: tuple[str, str]) -> VerificationResult | None:
        with self._lock:
            v = self._data.get(key)
            if v is None:
                return None
            self._data.move_to_end(key)
            return v

    def put(self, key: tuple[str, str], value: VerificationResult) -> None:
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            if len(self._data) > self.max_size:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def __len__(self) -> int:  # pragma: no cover - trivial
        with self._lock:
            return len(self._data)


class BotService:
    """Singleton wrapper de :class:`BotVerifier`."""

    def __init__(self, *, max_cache: int = _DEFAULT_MAX) -> None:
        self._cache = _LRUCache(max_size=max_cache)
        self._verifier: BotVerifier | None = None

    def reset_cache(self) -> None:
        self._cache.clear()

    def invalidate(self) -> None:
        """T-B-55 — invalide cache + verifier mémorisé.

        Appelé par ``ip_ranges_service.refresh_once`` après le swap du
        store : sans ça, le ``BotVerifier`` cached pointe sur l'ancien
        ``IpRangeStore`` et les CIDR nouvellement publiés ne sont pas
        consultés. Vider le cache LRU est aussi nécessaire : une IP
        précédemment classée ``spoofed`` (absente des ranges) peut
        devenir ``verified`` après refresh.
        """
        self._cache.clear()
        self._verifier = None

    def get_verifier(self) -> BotVerifier:
        if self._verifier is None:
            store: IpRangeStore = get_service().store
            self._verifier = BotVerifier(ip_store=store)
        return self._verifier

    def verify_cached(
        self,
        *,
        user_agent: str,
        client_ip: str,
    ) -> VerificationResult:
        """Vérifie en lookup cache, fallback sync verifier, met en cache."""
        key = (user_agent, client_ip)
        cached = self._cache.get(key)
        if cached is not None:
            bot_verify_cache_hits_total.labels(result=cached.status).inc()
            return cached

        bot_verify_cache_misses_total.inc()
        result = self.get_verifier().verify_sync(user_agent=user_agent, client_ip=client_ip)
        self._cache.put(key, result)
        return result


_singleton: BotService | None = None
_lock = threading.Lock()


def get_bot_service() -> BotService:
    global _singleton
    if _singleton is None:
        with _lock:
            if _singleton is None:
                _singleton = BotService()
    return _singleton


def reset_bot_service() -> None:
    """Helper testable : reset complet du singleton + cache."""
    global _singleton
    with _lock:
        if _singleton is not None:
            _singleton.reset_cache()
        _singleton = None
