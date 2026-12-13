"""Phase 6.5 étape 3 — connecteur Splunk (search REST API).

Exécute une recherche SPL fournie par l'utilisateur qui produit des lignes
``(url, valeur)`` et injecte la métrique dans ``url_metrics`` (phase 6.2),
via le socle programmatique ``import_metric_values`` (comme GA4/Matomo).

Contrairement à GA4/Matomo (métriques d'un catalogue fixe), Splunk est
générique : l'utilisateur écrit sa recherche (``search index=web | stats
count by url``), désigne le champ URL et le champ valeur, et nomme la
métrique stockée. Le nom stocké sert de clé de segment (``metric_filter``).

Auth : Splunk self-hosted / Cloud → l'utilisateur fournit l'URL du
management port REST (``https://splunk:8089``) et un token. Le token part
en en-tête ``Authorization: Bearer`` (jamais en query/log). L'URL passe le
garde SSRF (comme Matomo / les webhooks).

La couche réseau est isolée dans ``_run_search`` (mockable) : le mapping,
la validation et l'écriture sont testés sans réseau.
"""

from __future__ import annotations

import json
import re
from urllib.parse import urlsplit

import structlog

from logs_analyzer.services.url_metrics import ImportResult, import_metric_values
from logs_analyzer.services.url_safety import is_url_blocked

log = structlog.get_logger()

_MAX_DAYS = 365
_ROW_LIMIT = 100_000
# Nom de métrique stocké : identifiant simple (clé de segment metric_filter).
_METRIC_NAME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]{0,63}$")


class SplunkError(ValueError):
    """Paramètres Splunk invalides (mappé en 422 côté API)."""


def _normalize_search(search: str) -> str:
    """Une recherche Splunk doit commencer par ``search`` ou ``|``."""
    stripped = search.strip()
    if stripped.startswith("|") or stripped.lower().startswith("search "):
        return stripped
    return f"search {stripped}"


def _run_search(
    base_url: str,
    token: str,
    search: str,
    url_field: str,
    value_field: str,
    days: int,
) -> dict[str, float]:
    """Appelle Splunk ``search/jobs/export`` (JSON) — seam réseau.

    Retourne ``{url: valeur}``. Isolé pour être mocké en test.
    """
    import httpx

    endpoint = base_url.rstrip("/") + "/services/search/jobs/export"
    data = {
        "search": _normalize_search(search),
        "output_mode": "json",
        "earliest_time": f"-{days}d",
        "latest_time": "now",
        "count": str(_ROW_LIMIT),
    }
    headers = {"Authorization": f"Bearer {token}"}
    with httpx.Client(timeout=60.0) as client:
        resp = client.post(endpoint, data=data, headers=headers)
    resp.raise_for_status()

    # L'export renvoie du JSON ligne-par-ligne : un objet par résultat,
    # chacun sous la clé ``result``. Les lignes d'aperçu/messages sont
    # ignorées si elles ne portent pas les champs demandés.
    out: dict[str, float] = {}
    for line in resp.text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        result = obj.get("result") if isinstance(obj, dict) else None
        if not isinstance(result, dict):
            continue
        raw_url = result.get(url_field)
        raw_value = result.get(value_field)
        if raw_url in (None, "") or raw_value in (None, ""):
            continue
        try:
            out[str(raw_url)] = float(str(raw_value))
        except (TypeError, ValueError):
            continue
    return out


def sync(
    session_id: str,
    *,
    base_url: str,
    token: str,
    search: str,
    url_field: str,
    value_field: str,
    metric_name: str,
    days: int = 28,
) -> ImportResult:
    """Synchronise une recherche Splunk vers ``url_metrics``."""
    if not _METRIC_NAME_RE.match(metric_name.strip()):
        raise SplunkError(
            f"invalid metric name {metric_name!r} (lettres/chiffres/_, débute par une lettre)"
        )
    if not (1 <= days <= _MAX_DAYS):
        raise SplunkError(f"days must be in [1, {_MAX_DAYS}]")
    if not search.strip():
        raise SplunkError("search (SPL) required")
    if not url_field.strip() or not value_field.strip():
        raise SplunkError("url_field and value_field required")

    parsed = urlsplit(base_url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise SplunkError(f"invalid Splunk base_url {base_url!r}")
    if is_url_blocked(base_url):
        raise SplunkError("Splunk base_url refused by SSRF guard (private/loopback address)")
    if not token.strip():
        raise SplunkError("token required")

    values = _run_search(
        base_url,
        token,
        search,
        url_field.strip(),
        value_field.strip(),
        days,
    )
    if not values:
        raise SplunkError("Splunk returned no (url, value) rows for this search/window")

    metric = metric_name.strip()
    result = import_metric_values(
        session_id,
        metric,
        values,
        # Ni le token ni la recherche (index potentiellement sensible) ne
        # sont tracés — seulement l'hôte, la métrique et la fenêtre.
        source_file=f"splunk:{parsed.netloc}:{metric}:{days}d",
    )
    log.info(
        "splunk.synced",
        session_id=session_id,
        host=parsed.netloc,
        metric=metric,
        urls=result.rows_imported,
    )
    return result


__all__ = ["SplunkError", "sync"]
