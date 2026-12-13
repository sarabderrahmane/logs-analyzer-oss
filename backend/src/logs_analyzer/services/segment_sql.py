"""Phase 6.4 étape 3 — traduction d'un segment nommé en filtre ``log_hits``.

Réutilisé par le moteur d'alertes pour scoper une règle à un segment
(« pic de 5xx SUR les pages /produit »). Ne construit que les
dimensions de PÉRIMÈTRE (url/section/template/host/indexable +
metric_filter) : ``bot_family`` et ``status`` restent la propriété des
conditions d'alerte, on ne les injecte pas ici pour éviter les
conflits.

La résolution est *vivante* : on lit ``segments.params_json`` à chaque
évaluation, donc modifier le segment met à jour les alertes qui le
référencent (cohérent avec la résolution serveur ?segment_id=, 6.1).
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from logs_analyzer.api._filters import (
    UrlFilters,
    build_host_clause,
    build_url_clause,
    parse_metric_filter,
    validate_regex_filter,
)
from logs_analyzer.sqlite_util import connect_metadata


class SegmentNotFound(LookupError):
    """Le ``segment_id`` référencé n'existe plus."""


def load_segment_params(segment_id: str) -> dict[str, Any]:
    """Charge ``params_json`` d'un segment nommé. Lève SegmentNotFound."""
    conn = connect_metadata()
    try:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT params_json FROM segments WHERE id = ?", (segment_id,)
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        raise SegmentNotFound(segment_id)
    try:
        return dict(json.loads(row["params_json"] or "{}"))
    except json.JSONDecodeError:
        return {}


def _sections(raw: Any) -> tuple[str, ...]:
    if not raw:
        return ()
    return tuple(p.strip() for p in str(raw).split(",") if p.strip())


def build_segment_where(params: dict[str, Any]) -> tuple[str, list[object]]:
    """Traduit un dict de params de segment en ``(clause, params)``.

    ``clause`` est un fragment à ajouter en ``AND`` à un WHERE existant
    sur ``log_hits`` (vide si aucune dimension de périmètre). Les regex
    passent par le garde ReDoS.
    """
    pieces: list[str] = []
    out: list[object] = []

    url_regex = params.get("url_regex")
    if url_regex:
        validate_regex_filter(str(url_regex))
    url_filters = UrlFilters(
        url_glob=params.get("url_glob") or None,
        url_regex=str(url_regex) if url_regex else None,
        sections=_sections(params.get("section")),
        host=params.get("host") or None,
    )
    url_clause, url_params = build_url_clause(url_filters)
    if url_clause:
        pieces.append(url_clause)
        out.extend(url_params)
    host_clause, host_params = build_host_clause(url_filters.host)
    if host_clause:
        pieces.append(host_clause)
        out.extend(host_params)

    template = params.get("template")
    if template:
        pieces.append("COALESCE(page_template, '__unknown__') = ?")
        out.append(str(template))
    template_glob = params.get("template_glob")
    if template_glob:
        pieces.append("COALESCE(page_template, '') LIKE ?")
        out.append(str(template_glob))
    template_regex = params.get("template_regex")
    if template_regex:
        validate_regex_filter(str(template_regex))
        pieces.append("regexp_matches(COALESCE(page_template, ''), ?)")
        out.append(str(template_regex))

    indexable = params.get("indexable")
    if indexable is not None and indexable != "":
        val = str(indexable).strip().lower() in ("true", "1", "yes", "on")
        pieces.append("page_indexable = ?")
        out.append(val)

    metric_filter = params.get("metric_filter")
    if metric_filter:
        metric_clause, metric_params = parse_metric_filter(str(metric_filter))
        pieces.append(metric_clause)
        out.extend(metric_params)

    return " AND ".join(pieces), out
