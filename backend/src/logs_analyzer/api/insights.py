"""T-B-43 — Endpoints /sessions/{id}/insights."""

from __future__ import annotations

import csv
import io
import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from logs_analyzer import audit, metadata
from logs_analyzer.api._dependencies import validated_session_id
from logs_analyzer.api._filters import validate_regex_filter
from logs_analyzer.api._openapi import responses_404_409_422
from logs_analyzer.api._rbac import require_role
from logs_analyzer.insights import default_patterns, run_engine
from logs_analyzer.insights.engine import list_insights, set_insight_status
from logs_analyzer.schemas.insights import (
    InsightBulkStatusResponse,
    InsightBulkStatusUpdate,
    InsightRead,
    InsightsResponse,
    InsightsRunResponse,
    InsightStatusResponse,
    InsightStatusUpdate,
)

router = APIRouter(
    prefix="/sessions",
    tags=["insights"],
    responses=responses_404_409_422,
)


def _actions(evidence: dict[str, Any]) -> list[str]:
    value = evidence.get("recommended_actions")
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if isinstance(item, str)]


def _evidence_urls(value: Any) -> list[str]:
    urls: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key in {"url", "url_path"} and isinstance(child, str):
                urls.append(child)
            else:
                urls.extend(_evidence_urls(child))
    elif isinstance(value, list):
        for child in value:
            urls.extend(_evidence_urls(child))
    return urls


def _like(value: str, pattern: str) -> bool:
    expr = "^" + re.escape(pattern).replace("%", ".*").replace("_", ".") + "$"
    return re.match(expr, value) is not None


def _matches_segment(
    item: dict[str, Any],
    *,
    bot_family: str | None = None,
    status_min: int | None = None,
    status_max: int | None = None,
    section: str | None = None,
    url_glob: str | None = None,
    url_regex: str | None = None,
    template: str | None = None,
    template_glob: str | None = None,
    template_regex: str | None = None,
    indexable: bool | None = None,
) -> bool:
    evidence = item.get("evidence") or {}
    if not isinstance(evidence, dict):
        evidence = {}

    if bot_family and evidence.get("bot_family") not in {None, bot_family}:
        return False

    ev_template = evidence.get("template")
    if template and ev_template != template:
        return False
    if template_glob and (
        not isinstance(ev_template, str) or not _like(ev_template, template_glob)
    ):
        return False
    if template_regex:
        validate_regex_filter(template_regex)
        if not isinstance(ev_template, str) or not re.search(template_regex, ev_template):
            return False

    urls = _evidence_urls(evidence)
    if section:
        sections = [part.strip() for part in section.split(",") if part.strip()]
        if not urls or not any(url.startswith(f"/{part}") for part in sections for url in urls):
            return False
    if url_glob and (not urls or not any(_like(url, url_glob) for url in urls)):
        return False
    if url_regex:
        validate_regex_filter(url_regex)
        if not urls or not any(re.search(url_regex, url) for url in urls):
            return False

    if status_min is not None or status_max is not None:
        statuses = [
            int(row.get("crawl_status") or 0)
            for row in evidence.get("statuses", [])
            if isinstance(row, dict)
        ]
        if "hits_5xx" in evidence:
            statuses.append(500)
        if statuses:
            lo = status_min if status_min is not None else 100
            hi = status_max if status_max is not None else 599
            if not any(lo <= status <= hi for status in statuses):
                return False

    if indexable is not None:
        sample_values: list[bool] = []
        for row in evidence.get("sample_pages", []):
            if isinstance(row, dict) and isinstance(row.get("indexable"), bool):
                sample_values.append(row["indexable"])
        if sample_values and indexable not in sample_values:
            return False

    return True


def _actionable_items(
    session_id: str,
    status_filter: str | None,
    segment: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    items = [item for item in list_insights(session_id) if _actions(item.get("evidence") or {})]
    if segment:
        items = [item for item in items if _matches_segment(item, **segment)]
    if status_filter and status_filter != "all":
        items = [item for item in items if item.get("status", "todo") == status_filter]
    return items


_CSV_DANGEROUS_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(value: Any) -> Any:
    """Escape les cellules CSV qui peuvent être interprétées comme formule.

    Excel / Google Sheets / LibreOffice Calc traitent les cellules commençant
    par ``=``, ``+``, ``-``, ``@``, tab ou CR comme des formules (CVE-style
    "CSV injection"). On préfixe ces cellules avec une apostrophe ``'`` pour
    forcer l'interprétation littérale, sans casser le contenu réel.
    """
    if not isinstance(value, str):
        return value
    if value.startswith(_CSV_DANGEROUS_PREFIXES):
        return "'" + value
    return value


def _csv_export(items: list[dict[str, Any]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        [
            "status",
            "severity",
            "impact",
            "effort",
            "score",
            "pattern",
            "title",
            "summary",
            "actions",
            "note",
        ]
    )
    for item in items:
        evidence = item.get("evidence") or {}
        writer.writerow(
            [
                _csv_safe(item.get("status", "todo")),
                _csv_safe(item.get("severity", "")),
                _csv_safe(evidence.get("impact", "")),
                _csv_safe(evidence.get("effort", "")),
                item.get("score", 0),
                _csv_safe(item.get("pattern", "")),
                _csv_safe(item.get("title", "")),
                _csv_safe(item.get("summary", "")),
                _csv_safe(" | ".join(_actions(evidence))),
                _csv_safe(item.get("status_note") or ""),
            ]
        )
    return out.getvalue()


def _markdown_export(items: list[dict[str, Any]]) -> str:
    lines = ["# Plan d'action SEO", ""]
    if not items:
        lines.append("_Aucune action._")
        return "\n".join(lines) + "\n"
    for item in items:
        evidence = item.get("evidence") or {}
        lines.extend(
            [
                f"## {item.get('title', '')}",
                "",
                f"- Statut: {item.get('status', 'todo')}",
                f"- Severite: {item.get('severity', '')}",
                f"- Impact: {evidence.get('impact', '')}",
                f"- Effort: {evidence.get('effort', '')}",
                f"- Pattern: {item.get('pattern', '')}",
                f"- Score: {item.get('score', 0)}",
                f"- Note: {item.get('status_note') or ''}",
                "",
                str(item.get("summary", "")),
                "",
                "Actions:",
            ]
        )
        lines.extend(f"- {action}" for action in _actions(evidence))
        lines.append("")
    return "\n".join(lines)


def _ensure_processed(session_id: str) -> None:
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")
    if s.status != "processed":
        raise HTTPException(
            status_code=409,
            detail=f"session status = '{s.status}' (upload requis)",
        )


@router.get(
    "/{session_id}/insights",
    response_model=InsightsResponse,
    summary="T-B-43 — liste les insights detectes pour la session.",
)
async def get_insights(
    session_id: str = Depends(validated_session_id),
) -> InsightsResponse:
    _ensure_processed(session_id)
    items = list_insights(session_id)
    return InsightsResponse(
        items=[InsightRead(**i) for i in items],
        total=len(items),
    )


@router.get(
    "/{session_id}/action-plan/export",
    summary="Exporte le plan d'action SEO en CSV ou Markdown.",
)
async def export_action_plan(
    format: str = Query(default="csv", pattern=r"^(csv|md|markdown)$"),
    status: str | None = Query(default="all", pattern=r"^(all|todo|ignored|resolved)$"),
    bot_family: str | None = Query(default=None, min_length=1, max_length=64),
    status_min: int | None = Query(default=None, ge=100, le=599),
    status_max: int | None = Query(default=None, ge=100, le=599),
    section: str | None = Query(default=None, max_length=512),
    url_glob: str | None = Query(default=None, max_length=200),
    url_regex: str | None = Query(default=None, max_length=500),
    template: str | None = Query(default=None, max_length=200),
    template_glob: str | None = Query(default=None, max_length=200),
    template_regex: str | None = Query(default=None, max_length=500),
    indexable: bool | None = None,
    session_id: str = Depends(validated_session_id),
) -> Response:
    _ensure_processed(session_id)
    items = _actionable_items(
        session_id,
        status,
        {
            "bot_family": bot_family,
            "status_min": status_min,
            "status_max": status_max,
            "section": section,
            "url_glob": url_glob,
            "url_regex": url_regex,
            "template": template,
            "template_glob": template_glob,
            "template_regex": template_regex,
            "indexable": indexable,
        },
    )
    fmt = "markdown" if format in {"md", "markdown"} else "csv"
    if fmt == "csv":
        body = _csv_export(items)
        media_type = "text/csv; charset=utf-8"
        filename = f"action-plan-{session_id}.csv"
    else:
        body = _markdown_export(items)
        media_type = "text/markdown; charset=utf-8"
        filename = f"action-plan-{session_id}.md"
    return Response(
        content=body,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/{session_id}/insights:run",
    response_model=InsightsRunResponse,
    summary="T-B-43 — execute les patterns d'insights et persiste les resultats.",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def run_insights(
    session_id: str = Depends(validated_session_id),
) -> InsightsRunResponse:
    _ensure_processed(session_id)
    patterns = default_patterns()
    items = run_engine(session_id, patterns=patterns)
    audit.record(
        action="insights.run",
        target_type="session",
        target_id=session_id,
        payload={"insights_count": len(items), "patterns": len(patterns)},
    )
    return InsightsRunResponse(
        items=[InsightRead(**i) for i in items],
        total=len(items),
        patterns_executed=len(patterns),
    )


@router.put(
    "/{session_id}/insights/{insight_key}/status",
    response_model=InsightStatusResponse,
    summary="Met a jour le statut workflow d'un insight.",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def update_insight_status(
    insight_key: str,
    payload: InsightStatusUpdate,
    session_id: str = Depends(validated_session_id),
) -> InsightStatusResponse:
    _ensure_processed(session_id)
    known_keys = {item["insight_key"] for item in list_insights(session_id)}
    if insight_key not in known_keys:
        raise HTTPException(status_code=404, detail=f"insight not found: {insight_key}")
    item = set_insight_status(
        session_id,
        insight_key,
        payload.status,
        note=payload.note,
    )
    audit.record(
        action="insights.status_update",
        target_type="session",
        target_id=session_id,
        payload={
            "insight_key": insight_key,
            "status": payload.status,
            "has_note": bool(payload.note),
        },
    )
    return InsightStatusResponse(**item)


@router.put(
    "/{session_id}/insights/statuses",
    response_model=InsightBulkStatusResponse,
    summary="Met a jour le statut workflow de plusieurs insights.",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def bulk_update_insight_statuses(
    payload: InsightBulkStatusUpdate,
    session_id: str = Depends(validated_session_id),
) -> InsightBulkStatusResponse:
    _ensure_processed(session_id)
    known_keys = {item["insight_key"] for item in list_insights(session_id)}
    missing = [key for key in payload.insight_keys if key not in known_keys]
    if missing:
        raise HTTPException(
            status_code=404,
            detail={"missing": missing[:20], "missing_count": len(missing)},
        )
    items = [
        InsightStatusResponse(
            **set_insight_status(
                session_id,
                key,
                payload.status,
                note=payload.note,
            )
        )
        for key in payload.insight_keys
    ]
    audit.record(
        action="insights.bulk_status_update",
        target_type="session",
        target_id=session_id,
        payload={
            "count": len(items),
            "status": payload.status,
            "has_note": bool(payload.note),
        },
    )
    return InsightBulkStatusResponse(items=items, updated=len(items))
