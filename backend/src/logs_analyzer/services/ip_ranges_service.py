"""T-B-07 — Service IP ranges stateful (singleton process-wide).

Avant T-B-07 : `fetch_ip_ranges()` était re-téléchargé à chaque ingest.
Si réseau instable ou Google 5xx → store vide → bots tous marqués
"non vérifiés" silencieusement → bruit dans les checks Cat 10.

Maintenant :
- Au startup : chargement immédiat depuis le cache disque
  (``data/ip_ranges_cache/<operator>.json``). Le service est prêt à
  servir avant la première requête HTTP entrante.
- En arrière-plan : task asyncio qui rafraîchit toutes les
  `ip_ranges_refresh_hours` heures (défaut 6h). Sauvegarde atomique
  sur disque.
- Échec d'une source : on garde la version précédente du store +
  warning structlog. Aucun crash.
- Métriques exposées : nombre de CIDR par opérateur, dernière maj,
  source successes / failures.

Le service est exposé via :func:`get_service`. L'ingester et les routes
``/health/ready`` et ``/info`` le consomment.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import structlog

from logs_analyzer.bot_verifier import (
    IP_RANGE_SOURCES,
    IpRangeStore,
    _extract_cidrs_from_payload,
    fetch_ip_ranges,
)
from logs_analyzer.config import get_settings, ip_ranges_cache_dir

log = structlog.get_logger()


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------


@dataclass
class IpRangesMetrics:
    """Snapshot lisible pour /health/ready et /info."""

    last_refresh_at: datetime | None = None
    last_refresh_age_seconds: float | None = None
    cidr_count_by_operator: dict[str, int] = field(default_factory=dict)
    sources_ok: int = 0
    sources_failed: int = 0
    refresh_count: int = 0
    cache_dir: str = ""


@dataclass
class IpRangesService:
    """Singleton stateful — détient le store + la task de refresh."""

    store: IpRangeStore = field(default_factory=IpRangeStore)
    last_refresh_at: datetime | None = None
    sources_ok: int = 0
    sources_failed: int = 0
    refresh_count: int = 0
    _refresh_task: asyncio.Task[None] | None = None
    _shutdown_event: asyncio.Event | None = None
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    # ----- bootstrap & lifecycle -----

    def load_from_cache(self) -> int:
        """Charge synchroenement les JSON cachés sur disque. Retourne le nombre
        d'opérateurs chargés."""
        cache_dir = ip_ranges_cache_dir()
        loaded = 0
        for operator in IP_RANGE_SOURCES:
            f = cache_dir / f"{operator}.json"
            if not f.exists():
                continue
            try:
                with f.open("r", encoding="utf-8") as fh:
                    payload = json.load(fh)
                # Le cache stocke le payload combiné par opérateur (cf. _save_to_cache)
                cidrs: list[str] = []
                if isinstance(payload, dict) and "cidrs" in payload:
                    raw = payload.get("cidrs") or []
                    cidrs = [str(c) for c in raw if isinstance(c, str)]
                else:
                    cidrs = _extract_cidrs_from_payload(payload)
                self.store.add_ranges(operator, cidrs)
                loaded += 1
            except (OSError, json.JSONDecodeError) as exc:
                log.warning(
                    "ip_ranges.cache_load_failed",
                    operator=operator,
                    error=str(exc),
                )
        if loaded:
            log.info("ip_ranges.cache_loaded", operators=loaded)
        return loaded

    def _save_to_cache(self, operator: str, cidrs: list[str]) -> None:
        """Écriture atomique d'un opérateur en cache."""
        cache_dir = ip_ranges_cache_dir()
        target = cache_dir / f"{operator}.json"
        # Format simplifié : on stocke les CIDR extraits, pas le payload brut.
        # Permet de découpler le cache du format de chaque source officielle.
        body = {
            "operator": operator,
            "saved_at": datetime.now(UTC).isoformat(),
            "cidrs": cidrs,
        }
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            delete=False,
            dir=str(cache_dir),
            prefix=f".{operator}.",
            suffix=".tmp",
        ) as fh:
            json.dump(body, fh)
            tmp_path = Path(fh.name)
        # os.replace = atomic sur POSIX et Windows
        os.replace(tmp_path, target)

    async def refresh_once(self) -> None:
        """Re-télécharge tous les opérateurs et met à jour le store + cache."""
        async with self._lock:
            settings = get_settings()
            new_store = await fetch_ip_ranges(timeout=settings.ip_ranges_fetch_timeout_s)
            ok = 0
            failed = 0
            for operator, nets in new_store.ranges_by_operator.items():
                if not nets:
                    failed += 1
                    log.warning("ip_ranges.refresh_empty", operator=operator)
                    continue
                cidrs = [str(n) for n in nets]
                try:
                    self._save_to_cache(operator, cidrs)
                    ok += 1
                except OSError as exc:
                    failed += 1
                    log.warning(
                        "ip_ranges.cache_save_failed",
                        operator=operator,
                        error=str(exc),
                    )

            # Si on a au moins un opérateur OK, on bascule le store.
            # Sinon on garde l'ancien (résilience).
            if ok > 0:
                self.store = new_store
                self.last_refresh_at = datetime.now(UTC)
                self.sources_ok = ok
                self.sources_failed = failed
                self.refresh_count += 1
                # T-B-55 — propage le swap au bot_service : son verifier
                # cache l'ancien store et son LRU peut contenir des
                # classifications devenues fausses (IP nouvellement publiée
                # → passe de "spoofed" à "verified"). Import lazy pour
                # casser le cycle (bot_service importe ip_ranges_service).
                try:
                    from logs_analyzer.services.bot_service import (
                        get_bot_service,
                    )

                    get_bot_service().invalidate()
                except Exception as exc:
                    log.warning(
                        "ip_ranges.bot_service_invalidate_failed",
                        error=str(exc),
                    )
                log.info(
                    "ip_ranges.refresh_done",
                    sources_ok=ok,
                    sources_failed=failed,
                    cidr_total=sum(len(v) for v in new_store.ranges_by_operator.values()),
                )
            else:
                self.sources_failed = failed
                log.warning(
                    "ip_ranges.refresh_all_failed",
                    sources_failed=failed,
                    keeping="previous_store",
                )

    async def _refresh_loop(self, interval_s: float) -> None:
        assert self._shutdown_event is not None
        while not self._shutdown_event.is_set():
            try:
                await asyncio.wait_for(self._shutdown_event.wait(), timeout=interval_s)
                # Si on sort par shutdown, fin
                return
            except TimeoutError:
                # Tick : refresh
                try:
                    await self.refresh_once()
                except Exception as exc:
                    log.exception("ip_ranges.refresh_unexpected_error", error=str(exc))

    async def start(self) -> None:
        """Démarre le service : load cache + first refresh + task périodique."""
        settings = get_settings()
        # 1. Cache disque immédiat (sync)
        self.load_from_cache()
        # 2. Premier refresh non bloquant si autostart
        if settings.ip_ranges_autostart and settings.ip_ranges_refresh_hours > 0:
            self._shutdown_event = asyncio.Event()
            try:
                # Refresh immédiat (best-effort)
                await self.refresh_once()
            except Exception as exc:
                log.warning("ip_ranges.initial_refresh_failed", error=str(exc))
            # Task de fond
            interval_s = settings.ip_ranges_refresh_hours * 3600.0
            self._refresh_task = asyncio.create_task(
                self._refresh_loop(interval_s),
                name="ip_ranges_refresh_loop",
            )

    async def stop(self) -> None:
        """Arrête proprement la task périodique."""
        if self._shutdown_event is not None:
            self._shutdown_event.set()
        if self._refresh_task is not None:
            self._refresh_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._refresh_task
            self._refresh_task = None

    # ----- métriques -----

    def metrics(self) -> IpRangesMetrics:
        now = datetime.now(UTC)
        age_s: float | None = None
        if self.last_refresh_at is not None:
            age_s = (now - self.last_refresh_at).total_seconds()
        return IpRangesMetrics(
            last_refresh_at=self.last_refresh_at,
            last_refresh_age_seconds=age_s,
            cidr_count_by_operator={
                op: len(nets) for op, nets in self.store.ranges_by_operator.items()
            },
            sources_ok=self.sources_ok,
            sources_failed=self.sources_failed,
            refresh_count=self.refresh_count,
            cache_dir=str(ip_ranges_cache_dir()),
        )


# ---------------------------------------------------------------------------
# Singleton process
# ---------------------------------------------------------------------------


_service: IpRangesService | None = None


def get_service() -> IpRangesService:
    """Retourne le singleton process. Crée à la demande si absent.

    Note : en environnement multi-worker (gunicorn -w N), chaque worker
    a son propre singleton — c'est OK car le cache disque est partagé.
    """
    global _service
    if _service is None:
        _service = IpRangesService()
    return _service


def reset_service() -> None:
    """Réinitialise le singleton (tests uniquement)."""
    global _service
    # Best-effort : on ne peut pas await ici si pas de loop ; on cancel
    # juste la task si elle existe.
    if _service is not None and _service._refresh_task is not None:
        _service._refresh_task.cancel()
    _service = None


@contextmanager
def temp_service_override(service: IpRangesService) -> Iterator[None]:
    """Fixture utilitaire pour les tests : remplace le singleton."""
    global _service
    prev = _service
    _service = service
    try:
        yield
    finally:
        _service = prev


# ---------------------------------------------------------------------------
# Helpers consommateurs
# ---------------------------------------------------------------------------


def get_store() -> IpRangeStore:
    """Raccourci : `bot_verifier.BotVerifier(ip_store=get_store())`."""
    return get_service().store


def health_payload() -> dict[str, Any]:
    """Payload pour /health/ready et /info."""
    m = get_service().metrics()
    return {
        "last_refresh_at": (m.last_refresh_at.isoformat() if m.last_refresh_at else None),
        "last_refresh_age_seconds": m.last_refresh_age_seconds,
        "cidr_count_by_operator": m.cidr_count_by_operator,
        "sources_ok": m.sources_ok,
        "sources_failed": m.sources_failed,
        "refresh_count": m.refresh_count,
    }
