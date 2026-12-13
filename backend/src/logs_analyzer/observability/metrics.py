"""T-B-21 — Métriques Prometheus.

Métriques exposées (registre custom pour éviter de dépendre du global) :

  Counters
  --------
  - http_requests_total{method,path,status}
  - ingest_hits_processed_total{session_id}
  - ingest_failures_total{kind}
  - bot_verify_total{family,result}    # result ∈ {verified, spoofed, unverified}
  - fcrdns_lookups_total{result}       # result ∈ {hit, miss, timeout}
  - celery_jobs_total{state}           # state ∈ {queued, running, done, failed}

  Histograms
  ----------
  - http_request_duration_seconds{method,path}
  - ingest_duration_seconds
  - duckdb_query_duration_seconds{op}

  Gauges
  ------
  - ip_ranges_last_refresh_timestamp
  - celery_jobs_inflight

L'endpoint `/metrics` retourne le texte format Prometheus (text/plain
version 0.0.4).
"""

from __future__ import annotations

from time import perf_counter

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

# Registry custom — pas de pollution du DEFAULT global, et chaque process
# (uvicorn worker / celery worker) peut avoir son propre. Pour V1 on
# garde un seul registry par process.
REGISTRY = CollectorRegistry()


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

http_requests_total = Counter(
    "http_requests_total",
    "Nombre total de requêtes HTTP traitées.",
    labelnames=["method", "path", "status"],
    registry=REGISTRY,
)

http_request_duration_seconds = Histogram(
    "http_request_duration_seconds",
    "Durée des requêtes HTTP (en secondes).",
    labelnames=["method", "path"],
    registry=REGISTRY,
    # Buckets adaptés à du HTTP analytics : du sub-ms (cache hit) à 30s
    # (gros COUNT(*) sur DuckDB).
    buckets=(
        0.005,
        0.01,
        0.025,
        0.05,
        0.1,
        0.25,
        0.5,
        1.0,
        2.5,
        5.0,
        10.0,
        30.0,
    ),
)


# ---------------------------------------------------------------------------
# Ingest
# ---------------------------------------------------------------------------

ingest_hits_processed_total = Counter(
    "ingest_hits_processed_total",
    "Nombre cumulé de hits ingérés (incrémenté par batches lors du parsing).",
    labelnames=["session_id"],
    registry=REGISTRY,
)

ingest_failures_total = Counter(
    "ingest_failures_total",
    "Échecs d'ingest classés par cause.",
    labelnames=["kind"],  # parser_error / gzip_bomb / disk_full / other
    registry=REGISTRY,
)

ingest_duration_seconds = Histogram(
    "ingest_duration_seconds",
    "Durée d'un job d'ingest complet (de queued à done/failed).",
    registry=REGISTRY,
    buckets=(1, 5, 15, 30, 60, 180, 600, 1800, 3600),
)


# ---------------------------------------------------------------------------
# Bot verifier
# ---------------------------------------------------------------------------

bot_verify_total = Counter(
    "bot_verify_total",
    "Vérification de bot (UA → IP) — count par résultat.",
    labelnames=["family", "result"],
    registry=REGISTRY,
)

fcrdns_lookups_total = Counter(
    "fcrdns_lookups_total",
    "Forward-confirmed reverse DNS — count par résultat.",
    labelnames=["result"],  # hit, miss, timeout
    registry=REGISTRY,
)

ip_ranges_last_refresh_timestamp = Gauge(
    "ip_ranges_last_refresh_timestamp",
    "Timestamp Unix du dernier refresh réussi des IP ranges (toutes sources confondues).",
    registry=REGISTRY,
)


# ---------------------------------------------------------------------------
# Celery
# ---------------------------------------------------------------------------

celery_jobs_total = Counter(
    "celery_jobs_total",
    "Compteur cumulatif des transitions de Job (incrément au state change).",
    labelnames=["state"],  # queued, running, done, failed
    registry=REGISTRY,
)

celery_jobs_inflight = Gauge(
    "celery_jobs_inflight",
    "Nombre de jobs Celery actuellement non terminaux (queued + running).",
    registry=REGISTRY,
)


# ---------------------------------------------------------------------------
# DuckDB
# ---------------------------------------------------------------------------

duckdb_query_duration_seconds = Histogram(
    "duckdb_query_duration_seconds",
    "Durée des queries DuckDB (côté backend, hors network).",
    labelnames=["op"],  # ingest, query, count, etc.
    registry=REGISTRY,
    buckets=(0.001, 0.005, 0.025, 0.1, 0.5, 1, 5, 30),
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def render_latest() -> tuple[bytes, str]:
    """Retourne le payload `/metrics` (binaire) + content-type."""
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST


class Stopwatch:
    """Context manager pour observer une durée dans une `Histogram`.

    Usage :
        with Stopwatch(http_request_duration_seconds.labels("GET", "/x")):
            ...
    """

    def __init__(self, observer):  # type: ignore[no-untyped-def]
        self._observer = observer
        self._t0 = 0.0

    def __enter__(self) -> Stopwatch:
        self._t0 = perf_counter()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:  # type: ignore[no-untyped-def]
        self._observer.observe(perf_counter() - self._t0)
