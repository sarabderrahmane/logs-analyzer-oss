"""Phase 6.5 étape 2 — connecteur Matomo (Reporting API).

Récupère une métrique Matomo ventilée par URL de page
(``Actions.getPageUrls`` en mode plat) sur une fenêtre de N jours et
l'injecte dans ``url_metrics`` (phase 6.2). Réutilise le socle
programmatique ``import_metric_values`` posé pour GA4.

Auth : Matomo est self-hosted → l'utilisateur fournit son URL de base,
un ``token_auth`` et l'``idSite``. Le token part en POST (jamais en
query string, pour ne pas fuiter dans les logs serveur). L'URL de base
passe le garde SSRF (comme les webhooks).

La couche réseau est isolée dans ``_fetch_page_metrics`` (mockable) :
le mapping/validation/écriture est testé sans réseau.
"""

from __future__ import annotations

from urllib.parse import urlsplit

import structlog

from logs_analyzer.services.url_metrics import ImportResult, import_metric_values
from logs_analyzer.services.url_safety import is_url_blocked

log = structlog.get_logger()

# Métriques Matomo numériques exposées (nom API → nom stocké). Le nom
# stocké sert de clé de segment (metric_filter).
MATOMO_METRICS: dict[str, str] = {
    "nb_visits": "matomo_visits",
    "nb_hits": "matomo_pageviews",
    "nb_uniq_visitors": "matomo_uniq_visitors",
    "entry_nb_visits": "matomo_entries",
    "exit_nb_visits": "matomo_exits",
}

_MAX_DAYS = 365
_ROW_LIMIT = 100_000


class MatomoError(ValueError):
    """Paramètres Matomo invalides (mappé en 422 côté API)."""


def _fetch_page_metrics(
    base_url: str, token_auth: str, site_id: str, matomo_metric: str, days: int
) -> dict[str, float]:
    """Appelle Matomo Actions.getPageUrls (flat) — seam réseau.

    Retourne ``{page_path: value}``. Isolé pour être mocké en test.
    """
    import httpx

    endpoint = base_url.rstrip("/") + "/index.php"
    # token_auth en POST (recommandation Matomo) pour ne pas exposer le
    # token dans l'URL / les access logs.
    data = {
        "module": "API",
        "method": "Actions.getPageUrls",
        "idSite": site_id,
        "period": "range",
        "date": f"last{days}",
        "format": "JSON",
        "flat": "1",
        "filter_limit": str(_ROW_LIMIT),
        "token_auth": token_auth,
    }
    with httpx.Client(timeout=30.0) as client:
        resp = client.post(endpoint, data=data)
    resp.raise_for_status()
    payload = resp.json()

    # Matomo renvoie une erreur sous forme d'objet {result:error,message}.
    if isinstance(payload, dict) and payload.get("result") == "error":
        raise MatomoError(f"Matomo API error: {payload.get('message', 'unknown')}")
    if not isinstance(payload, list):
        raise MatomoError("unexpected Matomo response (expected a flat list)")

    out: dict[str, float] = {}
    for row in payload:
        if not isinstance(row, dict):
            continue
        # ``url`` (absolu) si présent, sinon ``label`` (chemin en mode plat).
        raw_url = row.get("url") or row.get("label")
        value = row.get(matomo_metric)
        if not raw_url or value is None:
            continue
        try:
            out[str(raw_url)] = float(value)
        except (TypeError, ValueError):
            continue
    return out


def sync(
    session_id: str,
    *,
    base_url: str,
    token_auth: str,
    site_id: str,
    matomo_metric: str,
    days: int = 28,
) -> ImportResult:
    """Synchronise une métrique Matomo vers ``url_metrics``."""
    if matomo_metric not in MATOMO_METRICS:
        raise MatomoError(
            f"unknown Matomo metric {matomo_metric!r}; allowed: {sorted(MATOMO_METRICS)}"
        )
    if not (1 <= days <= _MAX_DAYS):
        raise MatomoError(f"days must be in [1, {_MAX_DAYS}]")
    if not str(site_id).strip().isdigit():
        raise MatomoError(f"invalid idSite {site_id!r} (expected a number)")

    parsed = urlsplit(base_url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise MatomoError(f"invalid Matomo base_url {base_url!r}")
    if is_url_blocked(base_url):
        raise MatomoError("Matomo base_url refused by SSRF guard (private/loopback address)")
    if not token_auth.strip():
        raise MatomoError("token_auth required")

    values = _fetch_page_metrics(base_url, token_auth, str(site_id).strip(), matomo_metric, days)
    if not values:
        raise MatomoError("Matomo returned no rows for this site/metric/window")

    stored_name = MATOMO_METRICS[matomo_metric]
    result = import_metric_values(
        session_id,
        stored_name,
        values,
        # Le token n'apparaît jamais dans la source tracée.
        source_file=f"matomo:{parsed.netloc}:site{site_id}:{matomo_metric}:{days}d",
    )
    log.info(
        "matomo.synced",
        session_id=session_id,
        host=parsed.netloc,
        metric=stored_name,
        urls=result.rows_imported,
    )
    return result


__all__ = ["MATOMO_METRICS", "MatomoError", "sync"]
