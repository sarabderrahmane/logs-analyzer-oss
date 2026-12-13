"""Scheduled exports — CRUD + tick.

Permet de planifier des exports analytics récurrents (top-urls, by-template,
orphans, stale, sample-hits) sur une session via une expression cron.

Pattern (réutilise l'infra ``services.export_jobs``) :

1. L'utilisateur POST ``/sessions/{id}/export-schedules`` avec
   ``cron``, ``resource``, ``fmt`` et les paramètres analytics
   (bot_family, segment, sort, status_min/max, etc).
2. ``next_run_at`` est calculé via ``croniter``.
3. Le tick beat ``logs_analyzer.export_schedules.tick`` (5 min) parcourt
   tous les schedules ``enabled=1 AND next_run_at <= now()``, les déclenche
   via :func:`enqueue_export_job`, met à jour ``last_run_at`` /
   ``last_job_id`` / ``next_run_at`` (= croniter.get_next()).

Tolérance aux pannes : si le dispatch Celery échoue (broker down), la
``next_run_at`` est quand même avancée pour ne pas refeu en boucle. L'erreur
est loggée et le ``last_job_id`` reste null.
"""

from __future__ import annotations

import json
import re
import sqlite3
import uuid as uuidlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

import structlog
from croniter import croniter

from logs_analyzer import jobs, metadata
from logs_analyzer.services.export_jobs import (
    ExportJobSpec,
    ExportResource,
    enqueue_export_job,
)
from logs_analyzer.sqlite_util import connect_metadata

log = structlog.get_logger()


ExportFormat = Literal["csv", "xlsx", "json", "parquet"]
_VALID_RESOURCES: tuple[str, ...] = (
    "top-urls",
    "by-template",
    "orphans",
    "stale",
    "sample-hits",
)
_VALID_FORMATS: tuple[str, ...] = ("csv", "xlsx", "json", "parquet")


@dataclass(frozen=True)
class ExportSchedule:
    id: str
    session_id: str
    resource: ExportResource
    fmt: ExportFormat
    cron: str
    params: dict[str, Any]
    enabled: bool
    last_run_at: str | None
    last_job_id: str | None
    next_run_at: str | None
    created_at: str
    updated_at: str


def _now() -> datetime:
    return datetime.now(UTC)


def _now_iso() -> str:
    return _now().strftime("%Y-%m-%dT%H:%M:%SZ")


def _next_run_iso(cron: str, base: datetime | None = None) -> str:
    base = base or _now()
    nxt: datetime = croniter(cron, base).get_next(datetime)
    return nxt.strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def _conn() -> Iterator[sqlite3.Connection]:
    conn = connect_metadata()
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _row_to_schedule(row: sqlite3.Row) -> ExportSchedule:
    params = json.loads(row["params_json"]) if row["params_json"] else {}
    return ExportSchedule(
        id=row["id"],
        session_id=row["session_id"],
        resource=row["resource"],
        fmt=row["fmt"],
        cron=row["cron"],
        params=params,
        enabled=bool(row["enabled"]),
        last_run_at=row["last_run_at"],
        last_job_id=row["last_job_id"],
        next_run_at=row["next_run_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def create_schedule(
    *,
    session_id: str,
    resource: str,
    fmt: str,
    cron: str,
    params: dict[str, Any] | None = None,
    enabled: bool = True,
) -> ExportSchedule:
    if resource not in _VALID_RESOURCES:
        raise ValueError(f"resource invalide: {resource!r}")
    if fmt not in _VALID_FORMATS:
        raise ValueError(f"fmt invalide: {fmt!r}")
    if not croniter.is_valid(cron):
        raise ValueError(f"cron invalide: {cron!r}")
    # Whitelist + validation des params métier (cf docstring de validate_params).
    cleaned_params = validate_params(params or {}, resource=resource)
    sid = str(uuidlib.uuid4())
    now = _now_iso()
    nxt = _next_run_iso(cron)
    params_json = json.dumps(cleaned_params, separators=(",", ":"))
    with _conn() as c:
        c.execute(
            """
            INSERT INTO export_schedules
                (id, session_id, resource, fmt, cron, params_json, enabled,
                 last_run_at, last_job_id, next_run_at, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?)
            """,
            (sid, session_id, resource, fmt, cron, params_json, 1 if enabled else 0, nxt, now, now),
        )
        row = c.execute("SELECT * FROM export_schedules WHERE id = ?", (sid,)).fetchone()
    return _row_to_schedule(row)


def get_schedule(schedule_id: str) -> ExportSchedule | None:
    with _conn() as c:
        row = c.execute("SELECT * FROM export_schedules WHERE id = ?", (schedule_id,)).fetchone()
    return _row_to_schedule(row) if row else None


def list_schedules(*, session_id: str | None = None) -> list[ExportSchedule]:
    with _conn() as c:
        if session_id is None:
            rows = c.execute("SELECT * FROM export_schedules ORDER BY created_at DESC").fetchall()
        else:
            rows = c.execute(
                "SELECT * FROM export_schedules WHERE session_id = ? ORDER BY created_at DESC",
                (session_id,),
            ).fetchall()
    return [_row_to_schedule(r) for r in rows]


def update_schedule(
    schedule_id: str,
    *,
    cron: str | None = None,
    params: dict[str, Any] | None = None,
    enabled: bool | None = None,
) -> ExportSchedule | None:
    fields: list[str] = []
    values: list[Any] = []
    if cron is not None:
        if not croniter.is_valid(cron):
            raise ValueError(f"cron invalide: {cron!r}")
        fields.append("cron = ?")
        values.append(cron)
        # Recalcule next_run_at avec le nouveau cron.
        fields.append("next_run_at = ?")
        values.append(_next_run_iso(cron))
    if params is not None:
        # Resource est immutable côté API : on relit la row existante pour
        # appliquer la validation stricte du sort (whitelist par resource).
        existing = get_schedule(schedule_id)
        resource = existing.resource if existing is not None else None
        cleaned = validate_params(params, resource=resource)
        fields.append("params_json = ?")
        values.append(json.dumps(cleaned, separators=(",", ":")))
    if enabled is not None:
        fields.append("enabled = ?")
        values.append(1 if enabled else 0)
    if not fields:
        return get_schedule(schedule_id)
    fields.append("updated_at = ?")
    values.append(_now_iso())
    values.append(schedule_id)
    with _conn() as c:
        c.execute(
            f"UPDATE export_schedules SET {', '.join(fields)} WHERE id = ?",  # noqa: S608
            tuple(values),
        )
    return get_schedule(schedule_id)


def delete_schedule(schedule_id: str) -> bool:
    with _conn() as c:
        cur = c.execute("DELETE FROM export_schedules WHERE id = ?", (schedule_id,))
        return cur.rowcount > 0


_ALLOWED_PARAM_KEYS: frozenset[str] = frozenset(
    {
        # Filtres URL (validés via build_url_clause).
        "url_glob",
        "url_regex",
        "sections",
        # Filtres segment (validés via _segment_clause au tick).
        "bot_family",
        "status_min",
        "status_max",
        "template",
        "template_glob",
        "template_regex",
        "indexable",
        # Sort (validé via whitelist côté serveur au tick).
        "sort",
        # Plafonds analytiques métier.
        "min_hits",
        "min_days",
        "limit",
    }
)


_TOP_URLS_SORT_WHITELIST: frozenset[str] = frozenset({"hits", "days_crawled", "url_path"})
_SEGMENT_RESOURCES: frozenset[str] = frozenset({"top-urls", "by-template"})
_BOT_FAMILY_RE = re.compile(r"^[a-z][a-z0-9_]+$")
_SECTION_RE_LOCAL = re.compile(r"^[a-zA-Z0-9_\-]{1,64}$")
_MAX_SORT_LEN = 128


def _validate_int_range(key: str, value: Any, lo: int, hi: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{key} must be an int in [{lo}, {hi}]")
    if not (lo <= value <= hi):
        raise ValueError(f"{key} must be in [{lo}, {hi}], got {value}")
    return int(value)


def _validate_str_max(key: str, value: Any, max_len: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{key} must be a string")
    if len(value) > max_len:
        raise ValueError(f"{key} too long (>{max_len} chars)")
    return value


def validate_params(params: dict[str, Any], *, resource: str | None = None) -> dict[str, Any]:
    """Whitelist + validation forte alignée sur les vrais endpoints
    ``/sessions/{id}/top-urls``, ``/by-template``, ``/orphans``, ``/stale``,
    ``/sample-hits`` et ``/exports``.

    Empêche qu'un utilisateur stocke des fragments SQL bruts
    (``filters_clause``, ``filters_params``, ``sort_field``) ou des valeurs
    out-of-range qui contournent les builders validés.

    Bornes alignées sur les query params :
    - ``bot_family``: ``^[a-z][a-z0-9_]+$``, ≤64 chars
    - ``status_min`` / ``status_max``: int [100, 599]
    - ``min_hits``: int [0, 1_000_000]
    - ``min_days``: int [1, 365]
    - ``limit``: int [1, 1_000_000]
    - ``url_glob`` / ``template`` / ``template_glob``: str ≤200
    - ``url_regex`` / ``template_regex``: str ≤500 + ReDoS guard
    - ``sections``: list de str ``^[a-zA-Z0-9_-]{1,64}$``, max 32
    - ``sort``: str ≤128 chars ; si ``resource`` est fourni, le field est
      revalidé strictement contre le whitelist (échec 422 au lieu d'un
      fallback silencieux ``hits:desc`` qui laisserait l'utilisateur
      croire que son tri est appliqué).

    Toute valeur invalide → ``ValueError`` (traduit en ``HTTPException
    422`` par la couche API). Toute clé hors whitelist est silencieusement
    droppée.
    """
    from logs_analyzer.api._filters import validate_regex_filter

    cleaned: dict[str, Any] = {}
    for key, value in params.items():
        if key not in _ALLOWED_PARAM_KEYS:
            continue
        if key == "url_glob":
            cleaned[key] = _validate_str_max(key, value, 200)
        elif key == "url_regex":
            cleaned[key] = _validate_str_max(key, value, 500)
            validate_regex_filter(value)
        elif key == "sections":
            if not isinstance(value, list):
                raise ValueError("sections must be a list of strings")
            if len(value) > 32:
                raise ValueError("sections: max 32 items")
            for section in value:
                if not isinstance(section, str) or not _SECTION_RE_LOCAL.match(section):
                    raise ValueError(f"section invalide: {section!r}")
            cleaned[key] = list(value)
        elif key == "bot_family":
            v = _validate_str_max(key, value, 64)
            if not _BOT_FAMILY_RE.match(v):
                raise ValueError(f"bot_family invalide: {v!r}")
            cleaned[key] = v
        elif key in ("status_min", "status_max"):
            cleaned[key] = _validate_int_range(key, value, 100, 599)
        elif key == "template" or key == "template_glob":
            cleaned[key] = _validate_str_max(key, value, 200)
        elif key == "template_regex":
            cleaned[key] = _validate_str_max(key, value, 500)
            validate_regex_filter(value)
        elif key == "indexable":
            if not isinstance(value, bool):
                raise ValueError("indexable must be a boolean")
            cleaned[key] = value
        elif key == "sort":
            v = _validate_str_max(key, value, _MAX_SORT_LEN)
            if v.count(":") > 1:
                raise ValueError(f"sort must be 'field' or 'field:direction', got {v!r}")
            # Si la resource est connue (create/patch), on valide le field
            # strictement plutôt que de fallback silencieusement au tick.
            if resource is not None:
                field = v.split(":", 1)[0]
                # Seul top-urls expose un vrai whitelist multi-champs. Pour
                # les autres resources, sort n'a pas d'effet (l'aggregator
                # impose son propre ordre) — on accepte sans bloquer.
                if resource == "top-urls" and field not in _TOP_URLS_SORT_WHITELIST:
                    allowed = ", ".join(sorted(_TOP_URLS_SORT_WHITELIST))
                    raise ValueError(
                        f"sort field {field!r} not allowed for resource "
                        f"{resource!r}. Allowed: {allowed}"
                    )
                if ":" in v:
                    direction = v.split(":", 1)[1].lower()
                    if direction not in ("asc", "desc"):
                        raise ValueError(
                            f"sort direction must be 'asc' or 'desc', got {direction!r}"
                        )
            cleaned[key] = v
        elif key == "min_hits":
            cleaned[key] = _validate_int_range(key, value, 0, 1_000_000)
        elif key == "min_days":
            cleaned[key] = _validate_int_range(key, value, 1, 365)
        elif key == "limit":
            cleaned[key] = _validate_int_range(key, value, 1, 1_000_000)
    return cleaned


def _params_to_spec(*, resource: str, fmt: str, params: dict[str, Any]) -> ExportJobSpec:
    """Reconstruit un ``ExportJobSpec`` à partir des paramètres stockés en
    utilisant les **mêmes builders SQL** que ``/sessions/{id}/exports``
    (``build_url_clause`` + segment SQL inline + ``parse_sort``).

    Alignement strict sur l'endpoint d'export manuel :
    - ``top-urls`` et ``by-template`` reçoivent URL + segment filters
      combinés dans la clause (cf ``_segment_clause`` dans ``sessions.py``).
    - ``orphans``, ``stale``, ``sample-hits`` n'acceptent que les URL filters
      dans la clause (segment n'est pas exposé par ces endpoints).
    - ``status_min`` / ``status_max`` / ``url_glob`` sont *aussi* passés sur
      le spec (legacy fields utilisés par ``rows_for_export`` pour
      ``sample-hits``).
    - ``parse_sort`` est appelé défensivement : si un ``sort`` legacy a
      un field hors whitelist, on retombe sur ``hits:desc`` au lieu de
      planter le tick.

    Empêche un schedule créé avec un ``filters_clause`` malicieux
    d'injecter du SQL au tick : tout fragment SQL est reconstruit ici.
    """
    from fastapi import HTTPException

    from logs_analyzer.api._filters import UrlFilters, build_url_clause
    from logs_analyzer.api._pagination import parse_sort

    sections = params.get("sections") or []
    url_filters = UrlFilters(
        url_glob=params.get("url_glob"),
        url_regex=params.get("url_regex"),
        sections=tuple(sections),
    )
    clause, fparams = build_url_clause(url_filters)
    combined_pieces: list[str] = [clause] if clause else []
    combined_params: list[Any] = list(fparams)

    # Segment filters ne s'appliquent qu'à top-urls / by-template, comme
    # l'endpoint /exports (cf sessions.py:_segment_clause).
    if resource in _SEGMENT_RESOURCES:
        if params.get("status_min") is not None:
            combined_pieces.append("status >= ?")
            combined_params.append(int(params["status_min"]))
        if params.get("status_max") is not None:
            combined_pieces.append("status <= ?")
            combined_params.append(int(params["status_max"]))
        if params.get("template") is not None:
            combined_pieces.append("COALESCE(page_template, '__unknown__') = ?")
            combined_params.append(str(params["template"]))
        if params.get("template_glob") is not None:
            combined_pieces.append("COALESCE(page_template, '') LIKE ?")
            combined_params.append(str(params["template_glob"]))
        if params.get("template_regex") is not None:
            combined_pieces.append("regexp_matches(COALESCE(page_template, ''), ?)")
            combined_params.append(str(params["template_regex"]))
        if params.get("indexable") is not None:
            combined_pieces.append("page_indexable = ?")
            combined_params.append(bool(params["indexable"]))

    combined = " AND ".join(combined_pieces)

    try:
        sort_field, sort_dir = parse_sort(
            params.get("sort"),
            whitelist=set(_TOP_URLS_SORT_WHITELIST),
            default_field="hits",
            default_dir="desc",
        )
    except HTTPException:
        sort_field, sort_dir = "hits", "desc"

    return ExportJobSpec(
        resource=resource,  # type: ignore[arg-type]
        fmt=fmt,  # type: ignore[arg-type]
        bot_family=params.get("bot_family", "googlebot"),
        filters_clause=combined,
        filters_params=combined_params,
        sort_field=sort_field,
        sort_dir=sort_dir,
        min_hits=int(params.get("min_hits") or 1),
        min_days=int(params.get("min_days") or 30),
        limit=params.get("limit"),
        # Legacy fields utilisés par rows_for_export pour sample-hits
        # (cf services.export_jobs:139). Top-urls / by-template les lisent
        # déjà dans la clause via segment.
        status_min=params.get("status_min"),
        status_max=params.get("status_max"),
        url_glob=params.get("url_glob"),
    )


def _due_schedules(now: datetime) -> list[ExportSchedule]:
    """Schedules enabled dont next_run_at <= now()."""
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM export_schedules "
            "WHERE enabled = 1 AND next_run_at IS NOT NULL AND next_run_at <= ?",
            (now_iso,),
        ).fetchall()
    return [_row_to_schedule(r) for r in rows]


def _claim_schedule(schedule_id: str, expected_next_run: str | None, cron: str) -> bool:
    """Compare-and-swap : avance ``next_run_at`` SI il vaut encore
    ``expected_next_run``. Retourne True si on a gagné le claim.

    Pattern utilisé pour rendre le tick concurrent-safe : si deux beat
    workers ticks en même temps, un seul des deux UPDATE matchera la
    WHERE clause (basée sur la valeur ancienne) — l'autre verra rowcount=0
    et passera son tour. Évite le double-fire.
    """
    now = _now_iso()
    nxt = _next_run_iso(cron)
    with _conn() as c:
        if expected_next_run is None:
            cur = c.execute(
                "UPDATE export_schedules SET next_run_at = ?, updated_at = ? "
                "WHERE id = ? AND next_run_at IS NULL",
                (nxt, now, schedule_id),
            )
        else:
            cur = c.execute(
                "UPDATE export_schedules SET next_run_at = ?, updated_at = ? "
                "WHERE id = ? AND next_run_at = ?",
                (nxt, now, schedule_id, expected_next_run),
            )
        return cur.rowcount > 0


def _mark_dispatched(schedule_id: str, *, job_id: str | None) -> None:
    """Patch ``last_run_at`` + ``last_job_id`` après dispatch. Le
    ``next_run_at`` a déjà été avancé par :func:`_claim_schedule`.
    """
    now = _now_iso()
    with _conn() as c:
        c.execute(
            "UPDATE export_schedules SET last_run_at = ?, last_job_id = ?, "
            "updated_at = ? WHERE id = ?",
            (now, job_id, now, schedule_id),
        )


def tick_due_schedules(*, dispatch: Any | None = None) -> dict[str, Any]:
    """Itère les schedules dus et enqueue un export pour chacun.

    ``dispatch`` est un callable optionnel ``(job_id) -> None`` qui pousse le
    job vers Celery. Par défaut ``export_task.delay``. En mode test on peut
    le remplacer par un no-op.

    Retourne un dict ``{processed, fired, errors}`` pour observabilité.
    """
    if dispatch is None:
        from logs_analyzer.tasks.export_task import export_task

        def _default_dispatch(job_id: str) -> None:
            export_task.delay(job_id)

        dispatch = _default_dispatch

    now = _now()
    due = _due_schedules(now)
    fired = 0
    errors = 0
    skipped = 0
    for sched in due:
        # Atomic claim : on avance ``next_run_at`` AVANT de dispatcher.
        # Si un autre tick concurrent essaie de claim le même schedule, son
        # UPDATE ... WHERE next_run_at = <ancien> retournera 0 rows et il
        # passera. Évite un double-fire en cas de tick qui chevauche.
        if not _claim_schedule(sched.id, sched.next_run_at, sched.cron):
            log.info("export_schedule.already_claimed", schedule_id=sched.id)
            continue

        # Skip si la session n'est plus processed (DuckDB pas encore créé,
        # ou session supprimée). Au lieu de générer un export vide, on log
        # et on attend le prochain tick (next_run_at déjà avancé par claim).
        sess = metadata.get_session(sched.session_id)
        if sess is None or sess.status != "processed":
            log.warning(
                "export_schedule.session_not_ready",
                schedule_id=sched.id,
                session_id=sched.session_id,
                session_status=sess.status if sess else None,
            )
            skipped += 1
            continue

        try:
            spec = _params_to_spec(
                resource=sched.resource,
                fmt=sched.fmt,
                params=sched.params,
            )
            job = enqueue_export_job(sched.session_id, spec)
            try:
                dispatch(job.id)
                # Patch ``last_run_at`` + ``last_job_id`` (le next_run_at est
                # déjà calculé par _claim_schedule).
                _mark_dispatched(sched.id, job_id=job.id)
                fired += 1
            except Exception as exc:
                log.exception(
                    "export_schedule.dispatch_failed",
                    schedule_id=sched.id,
                    job_id=job.id,
                    error=str(exc),
                )
                # P2 fix : marquer le job failed pour ne pas laisser un job
                # queued à vie quand le broker est down.
                with __import__("contextlib").suppress(Exception):
                    jobs.update_job(
                        job.id,
                        state="failed",
                        error=f"scheduled dispatch failed: {type(exc).__name__}",
                    )
                _mark_dispatched(sched.id, job_id=job.id)
                errors += 1
        except Exception as exc:
            log.exception(
                "export_schedule.tick_failed",
                schedule_id=sched.id,
                error=str(exc),
            )
            errors += 1
    log.info(
        "export_schedule.tick_done",
        processed=len(due),
        fired=fired,
        errors=errors,
        skipped=skipped,
    )
    return {
        "processed": len(due),
        "fired": fired,
        "errors": errors,
        "skipped": skipped,
    }
