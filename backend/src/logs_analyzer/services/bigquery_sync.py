"""Phase 6.5 étape 3 — connecteur BigQuery (jobs.query REST).

Exécute une requête SQL BigQuery fournie par l'utilisateur qui renvoie
deux colonnes ``(url, valeur)`` et injecte la métrique dans
``url_metrics`` (phase 6.2), via le socle ``import_metric_values`` (comme
GA4/Matomo/Splunk).

Auth : le même Service Account que GSC/GA4 (``google_credentials``), avec
le scope ``bigquery.readonly``, à autoriser en rôle « BigQuery Data
Viewer » + « BigQuery Job User » sur le projet. Pas de flow OAuth.

Comme Splunk, BigQuery est générique : l'utilisateur écrit son SQL,
désigne la colonne URL et la colonne valeur, et nomme la métrique
stockée (clé de segment ``metric_filter``).

La couche réseau est isolée dans ``_run_query`` (mockable en test).
"""

from __future__ import annotations

import re
from typing import Any

import structlog

from logs_analyzer.services.google_credentials import (
    SCOPE_BIGQUERY,
    GoogleNotAuthorizedError,
    get_credentials,
)
from logs_analyzer.services.url_metrics import ImportResult, import_metric_values

log = structlog.get_logger()

_ROW_LIMIT = 100_000
_QUERY_TIMEOUT_MS = 60_000
_METRIC_NAME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]{0,63}$")
# projectId BigQuery : lettres/chiffres/tirets (+ éventuel domaine:projet).
_PROJECT_ID_RE = re.compile(r"^[a-zA-Z0-9.\-:]{1,128}$")


class BigQueryError(ValueError):
    """Paramètres BigQuery invalides (mappé en 422 côté API)."""


def _build_service() -> Any:
    from googleapiclient.discovery import build

    creds = get_credentials(SCOPE_BIGQUERY)
    return build("bigquery", "v2", credentials=creds, cache_discovery=False)


def _run_query(project_id: str, query: str, url_column: str, value_column: str) -> dict[str, float]:
    """Appelle BigQuery jobs.query et projette (url, valeur) — seam réseau.

    Retourne ``{url: valeur}``. Isolé pour être mocké en test.
    """
    svc = _build_service()
    try:
        resp = (
            svc.jobs()
            .query(
                projectId=project_id,
                body={
                    "query": query,
                    "useLegacySql": False,
                    "maxResults": _ROW_LIMIT,
                    "timeoutMs": _QUERY_TIMEOUT_MS,
                },
            )
            .execute()
        )
    except Exception as exc:
        _raise_for_403(exc, project_id)
        raise

    if not resp.get("jobComplete", False):
        raise BigQueryError(
            "BigQuery: la requête n'a pas abouti dans le délai imparti — "
            "réduisez sa portée (LIMIT, filtre de date)."
        )

    fields = [f.get("name") for f in resp.get("schema", {}).get("fields", [])]
    try:
        url_idx = fields.index(url_column)
        val_idx = fields.index(value_column)
    except ValueError as exc:
        raise BigQueryError(
            f"colonnes {url_column!r}/{value_column!r} absentes du résultat "
            f"(colonnes: {', '.join(str(f) for f in fields) or '—'})"
        ) from exc

    out: dict[str, float] = {}
    for row in resp.get("rows", []) or []:
        cells = row.get("f") or []
        if len(cells) <= max(url_idx, val_idx):
            continue
        raw_url = cells[url_idx].get("v")
        raw_value = cells[val_idx].get("v")
        if raw_url in (None, "") or raw_value in (None, ""):
            continue
        try:
            out[str(raw_url)] = float(str(raw_value))
        except (TypeError, ValueError):
            continue
    return out


def _raise_for_403(exc: Exception, project_id: str) -> None:
    status_code: int | None = None
    try:
        from googleapiclient.errors import HttpError

        if isinstance(exc, HttpError):
            status_code = int(exc.resp.status)
    except ImportError:
        pass
    msg = str(exc)
    is_403 = status_code in (401, 403) or (
        status_code is None and ("403" in msg or "permission" in msg.lower())
    )
    if is_403:
        from logs_analyzer.services.google_credentials import get_service_account_email

        sa = get_service_account_email() or "<inconnu>"
        raise GoogleNotAuthorizedError(
            f"Le Service Account {sa} n'a pas accès au projet BigQuery "
            f"{project_id!r}. Accorde-lui « BigQuery Data Viewer » + "
            f"« BigQuery Job User ». Détail: {msg[:200]}"
        ) from exc


def sync(
    session_id: str,
    *,
    project_id: str,
    query: str,
    url_column: str,
    value_column: str,
    metric_name: str,
) -> ImportResult:
    """Synchronise une requête BigQuery vers ``url_metrics``."""
    if not _METRIC_NAME_RE.match(metric_name.strip()):
        raise BigQueryError(
            f"invalid metric name {metric_name!r} (lettres/chiffres/_, débute par une lettre)"
        )
    if not _PROJECT_ID_RE.match(project_id.strip()):
        raise BigQueryError(f"invalid BigQuery project id {project_id!r}")
    if not query.strip():
        raise BigQueryError("query (SQL) required")
    if not url_column.strip() or not value_column.strip():
        raise BigQueryError("url_column and value_column required")

    values = _run_query(project_id.strip(), query, url_column.strip(), value_column.strip())
    if not values:
        raise BigQueryError("BigQuery returned no (url, value) rows for this query")

    metric = metric_name.strip()
    result = import_metric_values(
        session_id,
        metric,
        values,
        # La requête (potentiellement sensible) n'est pas tracée.
        source_file=f"bigquery:{project_id.strip()}:{metric}",
    )
    log.info(
        "bigquery.synced",
        session_id=session_id,
        project_id=project_id.strip(),
        metric=metric,
        urls=result.rows_imported,
    )
    return result


__all__ = ["BigQueryError", "sync"]
