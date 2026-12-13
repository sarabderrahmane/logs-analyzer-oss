"""T-B-43 — Engine principal des insights.

Orchestrate les patterns, persiste les drafts en SQLite metadata.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid as uuidlib
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

import structlog

from logs_analyzer.sqlite_util import connect_metadata

log = structlog.get_logger()

# Ordre canonique des severities (plus haut = plus grave)
_SEVERITY_RANK: dict[str, int] = {
    "critical": 3,
    "major": 2,
    "minor": 1,
    "info": 0,
}


@dataclass
class InsightDraft:
    """Sortie d'un pattern, avant persistence."""

    pattern: str
    severity: str  # critical | major | minor | info
    title: str
    summary: str
    evidence: dict[str, Any] = field(default_factory=dict)
    score: int = 0  # 0-100, pour tri intra-severity


class InsightPattern(Protocol):
    """Contrat d'un pattern d'insight.

    Un pattern est un callable qui prend ``session_id`` et retourne
    une liste d'``InsightDraft``. Aucun side-effect (lecture seule
    log_hits / aggregator).
    """

    name: str

    def detect(self, session_id: str) -> list[InsightDraft]: ...


@contextmanager
def _conn() -> Any:
    c = connect_metadata()
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _insight_key(pattern: str, title: str, evidence: dict[str, Any]) -> str:
    """Stable key used to preserve workflow status across engine reruns."""
    scope = (
        evidence.get("category")
        or evidence.get("family")
        or evidence.get("template")
        or evidence.get("bot_family")
        or title
    )
    raw = json.dumps(
        {"pattern": pattern, "scope": scope},
        sort_keys=True,
        ensure_ascii=True,
        default=str,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _status_map(c: sqlite3.Connection, session_id: str) -> dict[str, sqlite3.Row]:
    rows = c.execute(
        """
        SELECT insight_key, status, note, updated_at
        FROM session_insight_statuses
        WHERE session_id = ?
        """,
        (session_id,),
    ).fetchall()
    return {str(r["insight_key"]): r for r in rows}


def _persist(session_id: str, drafts: list[InsightDraft]) -> list[dict[str, Any]]:
    """Insère les drafts en SQLite metadata, retourne la liste persistée."""
    out: list[dict[str, Any]] = []
    if not drafts:
        return out
    with _conn() as c:
        statuses = _status_map(c, session_id)
        # Purge les insights précédents pour cette session : on régénère à chaque run.
        c.execute("DELETE FROM session_insights WHERE session_id = ?", (session_id,))
        for d in drafts:
            iid = str(uuidlib.uuid4())
            ts = _now()
            key = _insight_key(d.pattern, d.title, d.evidence)
            status_row = statuses.get(key)
            status = str(status_row["status"]) if status_row is not None else "todo"
            note = status_row["note"] if status_row is not None else None
            status_updated_at = status_row["updated_at"] if status_row is not None else None
            c.execute(
                """
                INSERT INTO session_insights
                    (id, session_id, pattern, severity, title, summary,
                     evidence_json, score, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    iid,
                    session_id,
                    d.pattern,
                    d.severity,
                    d.title,
                    d.summary,
                    json.dumps(d.evidence),
                    d.score,
                    ts,
                ),
            )
            out.append(
                {
                    "id": iid,
                    "insight_key": key,
                    "session_id": session_id,
                    "pattern": d.pattern,
                    "severity": d.severity,
                    "title": d.title,
                    "summary": d.summary,
                    "evidence": d.evidence,
                    "score": d.score,
                    "created_at": ts,
                    "status": status,
                    "status_note": note,
                    "status_updated_at": status_updated_at,
                }
            )
    return out


def list_insights(session_id: str) -> list[dict[str, Any]]:
    """Lit les insights persistés pour une session, triés severity desc + score desc."""
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM session_insights WHERE session_id = ?",
            (session_id,),
        ).fetchall()
        statuses = _status_map(c, session_id)
    items = [_row_to_item(r, statuses) for r in rows]
    items.sort(
        key=lambda i: (
            -_SEVERITY_RANK.get(i["severity"], 0),
            -int(i["score"] or 0),
        )
    )
    return items


def _row_to_item(
    r: sqlite3.Row,
    statuses: dict[str, sqlite3.Row],
) -> dict[str, Any]:
    evidence = json.loads(r["evidence_json"] or "{}")
    key = _insight_key(r["pattern"], r["title"], evidence)
    status_row = statuses.get(key)
    return {
        "id": r["id"],
        "insight_key": key,
        "session_id": r["session_id"],
        "pattern": r["pattern"],
        "severity": r["severity"],
        "title": r["title"],
        "summary": r["summary"],
        "evidence": evidence,
        "score": int(r["score"] or 0),
        "created_at": r["created_at"],
        "status": str(status_row["status"]) if status_row is not None else "todo",
        "status_note": status_row["note"] if status_row is not None else None,
        "status_updated_at": (status_row["updated_at"] if status_row is not None else None),
    }


def set_insight_status(
    session_id: str,
    insight_key: str,
    status: str,
    *,
    note: str | None = None,
) -> dict[str, Any]:
    """Persist workflow status for an insight key."""
    if status not in {"todo", "ignored", "resolved"}:
        raise ValueError("status must be one of: todo, ignored, resolved")
    ts = _now()
    with _conn() as c:
        c.execute(
            """
            INSERT INTO session_insight_statuses (
                session_id, insight_key, status, note, updated_at
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(session_id, insight_key) DO UPDATE SET
                status = excluded.status,
                note = excluded.note,
                updated_at = excluded.updated_at
            """,
            (session_id, insight_key, status, note, ts),
        )
    return {
        "session_id": session_id,
        "insight_key": insight_key,
        "status": status,
        "note": note,
        "updated_at": ts,
    }


def run_engine(
    session_id: str,
    *,
    patterns: list[InsightPattern] | None = None,
) -> list[dict[str, Any]]:
    """Exécute tous les patterns + persiste + retourne les rows insérées.

    Erreur d'un pattern → log + skip (n'empêche pas les autres).
    """
    plist = patterns if patterns is not None else default_patterns()
    drafts: list[InsightDraft] = []
    for p in plist:
        try:
            drafts.extend(p.detect(session_id))
        except Exception as exc:
            log.warning(
                "insights.pattern_failed",
                pattern=getattr(p, "name", type(p).__name__),
                session_id=session_id,
                error=str(exc),
            )
    items = _persist(session_id, drafts)
    # T-B-52 — emet ``insight.created`` aux webhooks du projet, un seul
    # event par run (avec count + top-3 par severite) plutot que N events
    # pour 50 insights drop. Best-effort : un echec d'emission ne doit
    # pas faire echouer run_engine (lecteurs API attendent les items).
    if items:
        try:
            from logs_analyzer import metadata as _md
            from logs_analyzer.tasks.webhooks_task import emit_event_async

            session = _md.get_session(session_id)
            project_id = session.project_id if session is not None else None
            if project_id:
                # Tri severity desc puis score desc, comme list_insights —
                # le receiver voit les insights les plus graves en tete.
                ranked = sorted(
                    items,
                    key=lambda i: (
                        -_SEVERITY_RANK.get(str(i.get("severity") or ""), 0),
                        -int(i.get("score") or 0),
                    ),
                )
                top = [
                    {
                        "id": i["id"],
                        "pattern": i["pattern"],
                        "severity": i["severity"],
                        "title": i["title"],
                    }
                    for i in ranked[:3]
                ]
                emit_event_async(
                    project_id=project_id,
                    event="insight.created",
                    payload={
                        "session_id": session_id,
                        "insights_count": len(items),
                        "top": top,
                    },
                )
        except Exception as exc:
            log.warning(
                "insights.webhook_emit_failed",
                session_id=session_id,
                error=str(exc),
            )
    return items


def default_patterns() -> list[InsightPattern]:
    """Set de patterns activés par défaut."""
    from logs_analyzer.insights.patterns import (
        ai_bot_new_arrival,
        crawl_drop,
        crawl_quality_waste,
        desindexation_risk,
        gsc_crawl_waste,
        gsc_no_crawl_opportunity,
        orphan_burst,
        spike_5xx,
        static_waste,
        template_imbalance,
    )

    return [
        crawl_drop.CrawlDropPattern(),
        spike_5xx.Spike5xxPattern(),
        orphan_burst.OrphanBurstPattern(),
        crawl_quality_waste.CrawlQualityWastePattern(),
        desindexation_risk.DesindexationRiskPattern(),
        gsc_no_crawl_opportunity.GscNoCrawlOpportunityPattern(),
        gsc_crawl_waste.GscCrawlWastePattern(),
        ai_bot_new_arrival.AiBotNewArrivalPattern(),
        template_imbalance.TemplateImbalancePattern(),
        static_waste.StaticWastePattern(),
    ]
