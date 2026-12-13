"""Phase 6.2 étape 1 — import de métriques externes par URL.

Parse un CSV « url + N colonnes de métriques » et le stocke en format
long dans la table ``url_metrics`` de la DuckDB de session. Le type de
chaque colonne est détecté (``number`` si toutes les valeurs non vides
sont numériques, ``text`` sinon) et catalogué dans ``url_metric_defs``.

Ré-importer une métrique du même nom REMPLACE ses lignes (sémantique
idempotente : le CSV fait foi).
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

import structlog

from logs_analyzer.storage import (
    bulk_insert_via_copy,
    init_db,
    session_db_connection,
    url_full_hash,
)

log = structlog.get_logger()

# Alias acceptés pour la colonne URL (insensible à la casse).
_URL_COLUMNS = {"url", "url_path", "page", "address"}
MAX_METRIC_COLUMNS = 20
MAX_ROWS = 500_000
_METRIC_NAME_MAX = 64


class UrlMetricsImportError(ValueError):
    """CSV invalide (message utilisateur, mappé en 422 côté API)."""


@dataclass(frozen=True)
class MetricDef:
    metric: str
    kind: str  # number | text
    urls: int
    min_value: float | None
    max_value: float | None


@dataclass(frozen=True)
class ImportResult:
    metrics: list[MetricDef]
    rows_imported: int
    rows_skipped: int


def _split_url(raw: str) -> tuple[str, str] | None:
    """Normalise une cellule URL en (path, query) — None si inutilisable."""
    value = raw.strip()
    if not value:
        return None
    if value.startswith(("http://", "https://")):
        parts = urlsplit(value)
        path = parts.path or "/"
        return path, parts.query
    if not value.startswith("/"):
        value = f"/{value}"
    path, _, query = value.partition("?")
    return path, query


def _detect_kinds(header: list[str], rows: list[list[str]], url_idx: int) -> dict[int, str]:
    """number si TOUTES les valeurs non vides de la colonne sont numériques."""
    kinds: dict[int, str] = {}
    for idx, name in enumerate(header):
        if idx == url_idx:
            continue
        kind = "number"
        seen_value = False
        for row in rows:
            if idx >= len(row):
                continue
            cell = row[idx].strip()
            if not cell:
                continue
            seen_value = True
            try:
                float(cell.replace(",", "."))
            except ValueError:
                kind = "text"
                break
        kinds[idx] = kind if seen_value else "text"
        del name
    return kinds


def import_csv(session_id: str, content: bytes, *, source_file: str | None = None) -> ImportResult:
    """Importe un CSV de métriques par URL dans la session."""
    init_db(session_id)
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise UrlMetricsImportError("CSV must be UTF-8 encoded") from exc

    reader = csv.reader(io.StringIO(text))
    try:
        header = next(reader)
    except StopIteration as exc:
        raise UrlMetricsImportError("CSV is empty") from exc
    header = [h.strip() for h in header]

    url_idx = next((i for i, h in enumerate(header) if h.lower() in _URL_COLUMNS), None)
    if url_idx is None:
        raise UrlMetricsImportError(
            "CSV must contain a 'url' column (accepted: url, url_path, page, address)"
        )
    metric_names = {i: h for i, h in enumerate(header) if i != url_idx and h}
    if not metric_names:
        raise UrlMetricsImportError("CSV has no metric column besides the url")
    if len(metric_names) > MAX_METRIC_COLUMNS:
        raise UrlMetricsImportError(
            f"too many metric columns ({len(metric_names)} > {MAX_METRIC_COLUMNS})"
        )
    for name in metric_names.values():
        if len(name) > _METRIC_NAME_MAX:
            raise UrlMetricsImportError(f"metric name too long: {name[:80]!r}")

    data_rows: list[list[str]] = []
    for row in reader:
        if not row:
            continue
        data_rows.append(row)
        if len(data_rows) > MAX_ROWS:
            raise UrlMetricsImportError(f"too many rows (> {MAX_ROWS})")
    if not data_rows:
        raise UrlMetricsImportError("CSV has a header but no data rows")

    kinds = _detect_kinds(header, data_rows, url_idx)
    now = datetime.now(UTC).replace(tzinfo=None)

    inserts: list[tuple[Any, ...]] = []
    skipped = 0
    per_metric_urls: dict[str, int] = dict.fromkeys(metric_names.values(), 0)
    per_metric_min: dict[str, float | None] = dict.fromkeys(metric_names.values())
    per_metric_max: dict[str, float | None] = dict.fromkeys(metric_names.values())

    for row in data_rows:
        url_cell = row[url_idx] if url_idx < len(row) else ""
        split = _split_url(url_cell)
        if split is None:
            skipped += 1
            continue
        path, query = split
        h = url_full_hash(path, query)
        for idx, metric in metric_names.items():
            cell = (row[idx] if idx < len(row) else "").strip()
            if not cell:
                continue
            if kinds[idx] == "number":
                num = float(cell.replace(",", "."))
                inserts.append((str(h), path, metric, num, None, now.isoformat()))
                current_min = per_metric_min[metric]
                current_max = per_metric_max[metric]
                per_metric_min[metric] = num if current_min is None else min(current_min, num)
                per_metric_max[metric] = num if current_max is None else max(current_max, num)
            else:
                inserts.append((str(h), path, metric, None, cell[:1000], now.isoformat()))
            per_metric_urls[metric] += 1

    defs = [
        MetricDef(
            metric=metric,
            kind=kinds[idx],
            urls=per_metric_urls[metric],
            min_value=per_metric_min[metric],
            max_value=per_metric_max[metric],
        )
        for idx, metric in metric_names.items()
        if per_metric_urls[metric] > 0
    ]
    if not defs:
        raise UrlMetricsImportError("no usable value found in the CSV")

    _persist(session_id, defs, inserts, now, source_file)
    log.info(
        "url_metrics.imported",
        session_id=session_id,
        metrics=[d.metric for d in defs],
        rows=len(inserts),
        skipped=skipped,
    )
    return ImportResult(metrics=defs, rows_imported=len(inserts), rows_skipped=skipped)


_COLUMNS = ("url_full_hash", "url_path", "metric", "value_num", "value_text", "imported_at")


def _persist(
    session_id: str,
    defs: list[MetricDef],
    inserts: list[tuple[Any, ...]],
    now: datetime,
    source_file: str | None,
) -> None:
    """Écrit les métriques transactionnellement : ré-import d'un même nom
    = remplacement (la source fait foi)."""
    with session_db_connection(session_id) as conn:
        conn.execute("BEGIN TRANSACTION;")
        try:
            for d in defs:
                conn.execute("DELETE FROM url_metrics WHERE metric = ?", [d.metric])
                conn.execute("DELETE FROM url_metric_defs WHERE metric = ?", [d.metric])
                conn.execute(
                    "INSERT INTO url_metric_defs"
                    " (metric, kind, urls, min_value, max_value, imported_at, source_file)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [d.metric, d.kind, d.urls, d.min_value, d.max_value, now, source_file],
                )
            bulk_insert_via_copy(conn, "url_metrics", _COLUMNS, inserts)
            conn.execute("COMMIT;")
        except BaseException:
            conn.execute("ROLLBACK;")
            raise


def import_metric_values(
    session_id: str,
    metric: str,
    values: dict[str, float | int],
    *,
    source_file: str | None = None,
) -> ImportResult:
    """Phase 6.5 — injecte une métrique numérique par URL par programme.

    Entrée d'un connecteur (GA4, Matomo, BigQuery…) : ``values`` mappe une
    URL (path ou URL absolue) → valeur numérique. Même sémantique de
    remplacement par nom de métrique que ``import_csv``.
    """
    init_db(session_id)
    metric = metric.strip()
    if not metric or len(metric) > _METRIC_NAME_MAX:
        raise UrlMetricsImportError(f"invalid metric name: {metric[:80]!r}")
    if not values:
        raise UrlMetricsImportError("no values provided")

    now = datetime.now(UTC).replace(tzinfo=None)
    inserts: list[tuple[Any, ...]] = []
    skipped = 0
    vmin: float | None = None
    vmax: float | None = None
    for raw_url, raw_value in values.items():
        split = _split_url(str(raw_url))
        if split is None:
            skipped += 1
            continue
        path, query = split
        num = float(raw_value)
        h = url_full_hash(path, query)
        inserts.append((str(h), path, metric, num, None, now.isoformat()))
        vmin = num if vmin is None else min(vmin, num)
        vmax = num if vmax is None else max(vmax, num)

    if not inserts:
        raise UrlMetricsImportError("no usable URL in the provided values")

    defs = [
        MetricDef(metric=metric, kind="number", urls=len(inserts), min_value=vmin, max_value=vmax)
    ]
    _persist(session_id, defs, inserts, now, source_file)
    log.info(
        "url_metrics.imported_values",
        session_id=session_id,
        metric=metric,
        rows=len(inserts),
        skipped=skipped,
    )
    return ImportResult(metrics=defs, rows_imported=len(inserts), rows_skipped=skipped)


def list_metrics(session_id: str) -> list[dict[str, Any]]:
    """Catalogue des métriques importées (url_metric_defs)."""
    init_db(session_id)
    with session_db_connection(session_id, read_only=True) as conn:
        rows = conn.execute(
            "SELECT metric, kind, urls, min_value, max_value, imported_at, source_file"
            " FROM url_metric_defs ORDER BY metric"
        ).fetchall()
    return [
        {
            "metric": r[0],
            "kind": r[1],
            "urls": int(r[2]),
            "min_value": r[3],
            "max_value": r[4],
            "imported_at": str(r[5]),
            "source_file": r[6],
        }
        for r in rows
    ]


def delete_metric(session_id: str, metric: str) -> bool:
    """Supprime une métrique (lignes + catalogue). False si inconnue."""
    with session_db_connection(session_id) as conn:
        exists = conn.execute("SELECT 1 FROM url_metric_defs WHERE metric = ?", [metric]).fetchone()
        if exists is None:
            return False
        conn.execute("DELETE FROM url_metrics WHERE metric = ?", [metric])
        conn.execute("DELETE FROM url_metric_defs WHERE metric = ?", [metric])
    return True
