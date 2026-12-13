"""Alerting backend (Phase F).

Modèle :
- Une **règle** (``alert_rules``) cible une ``target_session_id`` (V1 — par
  session ; project-level viendra plus tard) et applique une condition
  parmi :

    - ``no_new_logs_h``        : aucun log_hits avec ts > now-N heures
    - ``no_googlebot_h``       : aucun hit Googlebot dans les N dernières heures
    - ``googlebot_5xx_pct``    : % de 5xx Googlebot > seuil sur N heures
    - ``crawl_log_mismatch_pct`` : % URLs crawl sans hit Googlebot > seuil

  La règle stocke ``threshold`` (float), ``window_hours`` (entier) et
  ``min_sample_size`` (évite les faux positifs sur petits volumes).

- Un **trigger** (``alert_triggers``) est créé à chaque évaluation qui
  matche, avec la valeur observée et le payload livré.

Delivery :
- Soit ``webhook_url`` (POST JSON Slack-compatible, signé HMAC si secret).
- Soit ``webhook_id`` (FK vers ``webhooks.id`` — réutilise les webhooks
  configurés par projet, livrés via ``services.webhooks.deliver_event``).

Cooldown : ne re-fire pas avant ``cooldown_minutes`` minutes après le
dernier trigger (anti-spam).
"""

from __future__ import annotations

import json
import math
import sqlite3
import uuid as uuidlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

import structlog

from logs_analyzer.services.url_safety import is_url_blocked
from logs_analyzer.sqlite_util import connect_metadata
from logs_analyzer.storage import db_exists, query

log = structlog.get_logger()


# ---------------------------------------------------------------------------
# Conditions
# ---------------------------------------------------------------------------


class AlertKind(StrEnum):
    NO_NEW_LOGS_H = "no_new_logs_h"
    NO_GOOGLEBOT_H = "no_googlebot_h"
    GOOGLEBOT_5XX_PCT = "googlebot_5xx_pct"
    CRAWL_LOG_MISMATCH_PCT = "crawl_log_mismatch_pct"
    # Phase 6.4 — alerting intelligent : anomalie de volume de crawl
    # Googlebot vs baseline saisonnière (même jour de semaine). Le
    # ``threshold`` est un nombre d'écarts-types (z-score), pas un
    # pourcentage : déclenche sur une CHUTE ≥ threshold σ sous la
    # moyenne des mêmes jours de semaine passés.
    GOOGLEBOT_CRAWL_ANOMALY = "googlebot_crawl_anomaly"


SUPPORTED_KINDS: frozenset[str] = frozenset(k.value for k in AlertKind)

# Kinds dont le ``threshold`` doit être une valeur de pourcentage 0..100.
# Les autres kinds ignorent threshold (déclenchent sur count==0).
_PCT_KINDS: frozenset[str] = frozenset(
    {AlertKind.GOOGLEBOT_5XX_PCT.value, AlertKind.CRAWL_LOG_MISMATCH_PCT.value}
)

# Nombre minimal de jours de baseline (même jour de semaine) requis pour
# calculer un écart-type exploitable. En-dessous, la règle ne déclenche
# pas (``reason=insufficient_baseline``) plutôt que de crier au loup.
_MIN_BASELINE_DAYS = 2


def _validate_threshold(kind: str, threshold: float) -> float:
    """Threshold doit être un nombre fini >= 0. Pour les kinds *_pct,
    il représente un pourcentage et doit appartenir à [0, 100]."""
    if not isinstance(threshold, (int, float)) or isinstance(threshold, bool):
        raise ValueError(f"threshold must be a number, got {type(threshold).__name__}")
    f = float(threshold)
    if not math.isfinite(f):
        raise ValueError(f"threshold must be finite, got {threshold!r}")
    if f < 0:
        raise ValueError(f"threshold must be >= 0, got {f}")
    if kind in _PCT_KINDS and f > 100:
        raise ValueError(f"threshold for {kind!r} is a percentage and must be in [0, 100], got {f}")
    return f


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------


@dataclass
class AlertRule:
    id: str
    project_id: str | None
    target_session_id: str | None
    name: str
    kind: str
    threshold: float
    window_hours: int
    min_sample_size: int
    webhook_url: str | None
    webhook_id: str | None
    enabled: bool
    cooldown_minutes: int
    last_evaluated_at: str | None
    last_value: float | None
    last_triggered_at: str | None
    created_at: str
    updated_at: str
    # T-B-53 — état machine 2 valeurs ('ok' | 'firing'). 'resolved' n'est pas
    # un état persistant : la transition firing -> ok émet un event
    # ``alert.resolved`` puis l'état devient 'ok'.
    last_state: str = "ok"
    # Phase 6.4 étape 2 — accusé de réception / résolution manuelle.
    acked_at: str | None = None
    acked_by: str | None = None
    resolved_at: str | None = None
    resolved_by: str | None = None
    # Phase 6.4 étape 3 — périmètre restreint à un segment nommé.
    segment_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AlertTrigger:
    id: str
    rule_id: str
    fired_at: str
    value: float | None
    payload: dict[str, Any]
    delivery_status: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "rule_id": self.rule_id,
            "fired_at": self.fired_at,
            "value": self.value,
            "payload": self.payload,
            "delivery_status": self.delivery_status,
        }


# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ensure_schema() -> None:
    """Idempotent : applique les migrations meta (table ``alert_rules``).

    Importe ``metadata`` pour s'assurer que la migration 0001 (sessions)
    soit appliquée avant les meta migrations qui en dépendent
    (notamment 0005_tenancy qui ALTER ``sessions``).
    """
    from logs_analyzer import metadata as _metadata
    from logs_analyzer.migrations_meta import apply_meta_migrations

    _metadata.init_db()
    conn = connect_metadata()
    try:
        apply_meta_migrations(conn)
    finally:
        conn.close()


@contextmanager
def _conn() -> Iterator[sqlite3.Connection]:
    _ensure_schema()
    conn = connect_metadata()
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _row_to_rule(row: sqlite3.Row) -> AlertRule:
    # ``last_state`` est introduit par migration 0016. Les tests qui
    # exposent une row legacy (mock ou ancienne DB pre-migration) verraient
    # un KeyError sans ce fallback ; on traite l'absence comme 'ok'.
    try:
        state = row["last_state"]
    except (IndexError, KeyError):
        state = "ok"

    def _opt(col: str) -> str | None:
        # Colonnes ajoutées par migration 0022 : fallback None si la row
        # provient d'une DB/mock pré-migration.
        try:
            val = row[col]
        except (IndexError, KeyError):
            return None
        return str(val) if val is not None else None

    return AlertRule(
        id=row["id"],
        project_id=row["project_id"],
        target_session_id=row["target_session_id"],
        name=row["name"],
        kind=row["kind"],
        threshold=float(row["threshold"]),
        window_hours=int(row["window_hours"]),
        min_sample_size=int(row["min_sample_size"]),
        webhook_url=row["webhook_url"],
        webhook_id=row["webhook_id"],
        enabled=bool(row["enabled"]),
        cooldown_minutes=int(row["cooldown_minutes"]),
        last_evaluated_at=row["last_evaluated_at"],
        last_value=row["last_value"],
        last_triggered_at=row["last_triggered_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        last_state=str(state) if state else "ok",
        acked_at=_opt("acked_at"),
        acked_by=_opt("acked_by"),
        resolved_at=_opt("resolved_at"),
        resolved_by=_opt("resolved_by"),
        segment_id=_opt("segment_id"),
    )


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


def create_rule(
    *,
    name: str,
    kind: str,
    threshold: float,
    window_hours: int = 24,
    target_session_id: str | None = None,
    project_id: str | None = None,
    min_sample_size: int = 0,
    webhook_url: str | None = None,
    webhook_id: str | None = None,
    enabled: bool = True,
    cooldown_minutes: int = 60,
    segment_id: str | None = None,
) -> AlertRule:
    if kind not in SUPPORTED_KINDS:
        raise ValueError(f"Unsupported alert kind {kind!r}. Allowed: {sorted(SUPPORTED_KINDS)}")
    threshold = _validate_threshold(kind, threshold)
    if window_hours < 1:
        raise ValueError("window_hours must be >= 1")
    if webhook_url and is_url_blocked(webhook_url):
        raise ValueError(f"url refused (SSRF guard): {webhook_url}")
    rid = str(uuidlib.uuid4())
    now = _now_iso()
    with _conn() as c:
        c.execute(
            """
            INSERT INTO alert_rules (
                id, project_id, target_session_id, name, kind, threshold,
                window_hours, min_sample_size, webhook_url, webhook_id,
                enabled, cooldown_minutes, segment_id,
                last_evaluated_at, last_value, last_triggered_at,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, ?, ?)
            """,
            (
                rid,
                project_id,
                target_session_id,
                name,
                kind,
                float(threshold),
                int(window_hours),
                int(min_sample_size),
                webhook_url,
                webhook_id,
                int(bool(enabled)),
                int(cooldown_minutes),
                segment_id,
                now,
                now,
            ),
        )
        row = c.execute("SELECT * FROM alert_rules WHERE id = ?", (rid,)).fetchone()
    assert row is not None
    return _row_to_rule(row)


def list_rules(
    *,
    enabled_only: bool = False,
    project_id: str | None = None,
) -> list[AlertRule]:
    with _conn() as c:
        where: list[str] = []
        params: list[Any] = []
        if enabled_only:
            where.append("enabled = 1")
        if project_id is not None:
            where.append("project_id = ?")
            params.append(project_id)
        sql = "SELECT * FROM alert_rules"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY created_at DESC"
        rows = c.execute(sql, tuple(params)).fetchall()
    return [_row_to_rule(r) for r in rows]


def get_rule(rule_id: str) -> AlertRule | None:
    with _conn() as c:
        row = c.execute("SELECT * FROM alert_rules WHERE id = ?", (rule_id,)).fetchone()
    return _row_to_rule(row) if row else None


def update_rule(rule_id: str, **fields: Any) -> AlertRule | None:
    if not fields:
        return get_rule(rule_id)
    allowed = {
        "name",
        "kind",
        "threshold",
        "window_hours",
        "min_sample_size",
        "webhook_url",
        "webhook_id",
        "enabled",
        "cooldown_minutes",
        "target_session_id",
        "project_id",
        "segment_id",
    }
    bad = set(fields) - allowed
    if bad:
        raise ValueError(f"Field(s) not updatable: {bad}")
    if "kind" in fields and fields["kind"] not in SUPPORTED_KINDS:
        raise ValueError(f"Unsupported alert kind: {fields['kind']!r}")
    # Re-valide le threshold sur PATCH si threshold OU kind change. Sans
    # ça, on pourrait switch kind=NO_NEW_LOGS_H (threshold=200 OK) →
    # kind=GOOGLEBOT_5XX_PCT (threshold=200 ne fait plus sens) sans erreur.
    if "threshold" in fields or "kind" in fields:
        existing = get_rule(rule_id) if "kind" not in fields or "threshold" not in fields else None
        new_kind = fields.get("kind", existing.kind if existing else None)
        new_threshold = fields.get("threshold", existing.threshold if existing else None)
        if new_kind is not None and new_threshold is not None:
            validated = _validate_threshold(new_kind, new_threshold)
            if "threshold" in fields:
                fields["threshold"] = validated
    if "webhook_url" in fields and fields["webhook_url"] and is_url_blocked(fields["webhook_url"]):
        raise ValueError(f"url refused (SSRF guard): {fields['webhook_url']}")
    if "enabled" in fields:
        fields["enabled"] = int(bool(fields["enabled"]))
    fields["updated_at"] = _now_iso()
    cols = ", ".join(f"{k} = ?" for k in fields)
    with _conn() as c:
        c.execute(
            f"UPDATE alert_rules SET {cols} WHERE id = ?",  # noqa: S608
            (*fields.values(), rule_id),
        )
        row = c.execute("SELECT * FROM alert_rules WHERE id = ?", (rule_id,)).fetchone()
    return _row_to_rule(row) if row else None


def delete_rule(rule_id: str) -> bool:
    with _conn() as c:
        cur = c.execute("DELETE FROM alert_rules WHERE id = ?", (rule_id,))
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Ack / résolution manuelle (phase 6.4 étape 2)
# ---------------------------------------------------------------------------


def ack_rule(rule_id: str, *, actor: str | None) -> AlertRule | None:
    """Accuse réception : silence les re-notifications tant que ``firing``.

    L'accusé n'a de sens que sur une règle en cours ; on l'enregistre
    quand même sans exiger l'état firing (l'UI n'affiche le bouton que
    dans ce cas). Retourne None si la règle n'existe pas.
    """
    now = _now_iso()
    with _conn() as c:
        cur = c.execute(
            "UPDATE alert_rules SET acked_at = ?, acked_by = ?, updated_at = ? WHERE id = ?",
            (now, actor, now, rule_id),
        )
        if cur.rowcount == 0:
            return None
    log.info("alerts.acked", rule_id=rule_id, actor=actor)
    return get_rule(rule_id)


def unack_rule(rule_id: str) -> AlertRule | None:
    """Retire l'accusé : les re-notifications reprennent."""
    now = _now_iso()
    with _conn() as c:
        cur = c.execute(
            "UPDATE alert_rules SET acked_at = NULL, acked_by = NULL, updated_at = ? WHERE id = ?",
            (now, rule_id),
        )
        if cur.rowcount == 0:
            return None
    return get_rule(rule_id)


def resolve_rule_manually(rule_id: str, *, actor: str | None) -> AlertRule | None:
    """Force ``firing → ok`` sans attendre le retour de la métrique.

    Émet un event ``alert.resolved`` (state ``resolved`` manuel) et
    efface l'accusé. No-op de notification si la règle n'était pas
    firing. Retourne None si la règle n'existe pas.
    """
    rule = get_rule(rule_id)
    if rule is None:
        return None
    now = _now_iso()
    was_firing = rule.last_state == "firing"
    with _conn() as c:
        c.execute(
            "UPDATE alert_rules SET last_state = 'ok', resolved_at = ?, resolved_by = ?, "
            "acked_at = NULL, acked_by = NULL, updated_at = ? WHERE id = ?",
            (now, actor, now, rule_id),
        )
    if was_firing:
        payload = {
            "rule_id": rule.id,
            "rule_name": rule.name,
            "kind": rule.kind,
            "resolved_at": now,
            "resolved_by": actor,
            "state": "resolved",
            "manual": True,
        }
        try:
            _deliver(rule, payload, event="alert.resolved")
        except Exception as exc:
            log.warning("alerts.manual_resolve_delivery_failed", rule_id=rule_id, error=str(exc))
    log.info("alerts.resolved_manually", rule_id=rule_id, actor=actor, was_firing=was_firing)
    return get_rule(rule_id)


def list_triggers(rule_id: str, *, limit: int = 50) -> list[AlertTrigger]:
    with _conn() as c:
        rows = c.execute(
            """
            SELECT id, rule_id, fired_at, value, payload_json, delivery_status
            FROM alert_triggers
            WHERE rule_id = ?
            ORDER BY fired_at DESC
            LIMIT ?
            """,
            (rule_id, int(limit)),
        ).fetchall()
    out: list[AlertTrigger] = []
    for r in rows:
        try:
            payload = json.loads(r["payload_json"] or "{}")
        except json.JSONDecodeError:
            payload = {}
        out.append(
            AlertTrigger(
                id=r["id"],
                rule_id=r["rule_id"],
                fired_at=r["fired_at"],
                value=r["value"],
                payload=payload,
                delivery_status=r["delivery_status"],
            )
        )
    return out


# ---------------------------------------------------------------------------
# Evaluator
# ---------------------------------------------------------------------------


@dataclass
class EvaluationResult:
    rule_id: str
    triggered: bool
    value: float | None
    sample_size: int
    reason: str
    payload: dict[str, Any]


def _and_seg(seg_where: str) -> str:
    """Fragment `` AND (...)`` à insérer dans un WHERE, ou vide."""
    return f" AND ({seg_where})" if seg_where else ""


def _segment_scope(rule: AlertRule) -> tuple[str, list[object]]:
    """Phase 6.4 étape 3 — clause de périmètre du segment ciblé (vivant).

    ("", []) si la règle n'a pas de ``segment_id``. Lève
    ``segment_sql.SegmentNotFound`` si le segment a disparu — le caller
    échoue en ``not triggered`` plutôt que d'élargir silencieusement le
    périmètre (une alerte scopée ne doit jamais crier sur toute la
    session par accident).
    """
    if not rule.segment_id:
        return "", []
    from logs_analyzer.services.segment_sql import (
        build_segment_where,
        load_segment_params,
    )

    return build_segment_where(load_segment_params(rule.segment_id))


def evaluate_rule(rule: AlertRule) -> EvaluationResult:
    """Évalue une règle et retourne le résultat (sans persister).

    Le caller doit ensuite décider de fire / record / deliver.
    """
    if not rule.target_session_id:
        return EvaluationResult(
            rule_id=rule.id,
            triggered=False,
            value=None,
            sample_size=0,
            reason="no target_session_id",
            payload={},
        )
    session_id = rule.target_session_id
    if not db_exists(session_id):
        return EvaluationResult(
            rule_id=rule.id,
            triggered=False,
            value=None,
            sample_size=0,
            reason="session db missing",
            payload={"session_id": session_id},
        )

    # Phase 6.4 étape 3 — périmètre segment (vivant). Résolu une fois,
    # injecté dans chaque condition.
    from logs_analyzer.services.segment_sql import SegmentNotFound

    try:
        seg_where, seg_params = _segment_scope(rule)
    except SegmentNotFound:
        return EvaluationResult(
            rule_id=rule.id,
            triggered=False,
            value=None,
            sample_size=0,
            reason="segment_not_found",
            payload={"session_id": session_id, "segment_id": rule.segment_id},
        )

    # ``log_hits.ts`` est un TIMESTAMP naïf qui contient l'heure UTC sans
    # offset (cf storage._row_to_csv_record). Si on passe un datetime
    # tz-aware, DuckDB convertit le paramètre vers le tz local de la
    # session (env TZ) pour la comparaison, ce qui décale d'1 ou 2 heures
    # selon le fuseau du serveur — les hits récents sortent alors de la
    # fenêtre et la règle ne se déclenche jamais. On force le cutoff naïf
    # pour rester aligné avec la sérialisation côté ingest.
    cutoff = (datetime.now(UTC) - timedelta(hours=int(rule.window_hours))).replace(tzinfo=None)

    if rule.kind == AlertKind.NO_NEW_LOGS_H.value:
        # seg_where = fragment vetté (build_segment_where : opérateurs d'un
        # ensemble fermé, valeurs toujours en params liés). Idem ci-dessous.
        sql = f"SELECT COUNT(*) FROM log_hits WHERE ts > ?{_and_seg(seg_where)}"  # noqa: S608
        rows = query(session_id, sql, (cutoff, *seg_params))
        n = int(rows[0][0]) if rows and rows[0] else 0
        return EvaluationResult(
            rule_id=rule.id,
            triggered=n == 0,
            value=float(n),
            sample_size=n,
            reason=f"hits_since_{rule.window_hours}h={n}",
            payload={
                "session_id": session_id,
                "window_hours": rule.window_hours,
                "hits_in_window": n,
            },
        )

    if rule.kind == AlertKind.NO_GOOGLEBOT_H.value:
        _base = "SELECT COUNT(*) FROM log_hits WHERE bot_family = 'googlebot' AND ts > ?"
        sql = f"{_base}{_and_seg(seg_where)}"
        rows = query(session_id, sql, (cutoff, *seg_params))
        n = int(rows[0][0]) if rows and rows[0] else 0
        return EvaluationResult(
            rule_id=rule.id,
            triggered=n == 0,
            value=float(n),
            sample_size=n,
            reason=f"googlebot_hits_since_{rule.window_hours}h={n}",
            payload={
                "session_id": session_id,
                "window_hours": rule.window_hours,
                "googlebot_hits": n,
            },
        )

    if rule.kind == AlertKind.GOOGLEBOT_5XX_PCT.value:
        sql = f"""
            SELECT
                COUNT(*) FILTER (WHERE status >= 500 AND status < 600) AS errs,
                COUNT(*) AS total
            FROM log_hits
            WHERE bot_family = 'googlebot' AND ts > ?{_and_seg(seg_where)}
            """  # noqa: S608
        rows = query(session_id, sql, (cutoff, *seg_params))
        errs, total = (rows[0][0], rows[0][1]) if rows and rows[0] else (0, 0)
        errs = int(errs or 0)
        total = int(total or 0)
        if total < max(rule.min_sample_size, 1):
            return EvaluationResult(
                rule_id=rule.id,
                triggered=False,
                value=0.0 if total == 0 else round(100 * errs / total, 2),
                sample_size=total,
                reason=f"sample_too_small total={total} min={rule.min_sample_size}",
                payload={
                    "session_id": session_id,
                    "googlebot_total": total,
                    "googlebot_5xx": errs,
                },
            )
        pct = round(100 * errs / total, 2)
        return EvaluationResult(
            rule_id=rule.id,
            triggered=pct >= rule.threshold,
            value=pct,
            sample_size=total,
            reason=f"5xx_pct={pct} threshold={rule.threshold}",
            payload={
                "session_id": session_id,
                "window_hours": rule.window_hours,
                "googlebot_total": total,
                "googlebot_5xx": errs,
                "pct": pct,
            },
        )

    if rule.kind == AlertKind.CRAWL_LOG_MISMATCH_PCT.value:
        # Segment appliqué au côté logs uniquement (crawl_pages n'a ni
        # template/host/indexable) : « URLs crawlées du segment non revues
        # par Googlebot ».
        sql = f"""
            WITH crawl AS (SELECT DISTINCT url_full_hash FROM crawl_pages),
                 logs AS (
                    SELECT DISTINCT url_full_hash FROM log_hits
                    WHERE bot_family = 'googlebot'{_and_seg(seg_where)}
                 )
            SELECT
                (SELECT COUNT(*) FROM crawl) AS crawl_total,
                (SELECT COUNT(*) FROM crawl c
                 WHERE NOT EXISTS (SELECT 1 FROM logs l WHERE l.url_full_hash = c.url_full_hash)
                ) AS not_in_logs
            """  # noqa: S608
        rows = query(session_id, sql, tuple(seg_params))
        crawl_total, not_in_logs = (rows[0][0], rows[0][1]) if rows and rows[0] else (0, 0)
        crawl_total = int(crawl_total or 0)
        not_in_logs = int(not_in_logs or 0)
        if crawl_total < max(rule.min_sample_size, 1):
            return EvaluationResult(
                rule_id=rule.id,
                triggered=False,
                value=0.0 if crawl_total == 0 else round(100 * not_in_logs / crawl_total, 2),
                sample_size=crawl_total,
                reason=f"crawl_too_small total={crawl_total}",
                payload={
                    "session_id": session_id,
                    "crawl_total": crawl_total,
                    "not_in_logs": not_in_logs,
                },
            )
        pct = round(100 * not_in_logs / crawl_total, 2)
        return EvaluationResult(
            rule_id=rule.id,
            triggered=pct >= rule.threshold,
            value=pct,
            sample_size=crawl_total,
            reason=f"mismatch_pct={pct} threshold={rule.threshold}",
            payload={
                "session_id": session_id,
                "crawl_total": crawl_total,
                "not_in_logs": not_in_logs,
                "pct": pct,
            },
        )

    if rule.kind == AlertKind.GOOGLEBOT_CRAWL_ANOMALY.value:
        return _evaluate_crawl_anomaly(rule, session_id, seg_where, seg_params)

    return EvaluationResult(
        rule_id=rule.id,
        triggered=False,
        value=None,
        sample_size=0,
        reason=f"unknown kind {rule.kind!r}",
        payload={},
    )


def _evaluate_crawl_anomaly(
    rule: AlertRule,
    session_id: str,
    seg_where: str = "",
    seg_params: list[object] | None = None,
) -> EvaluationResult:
    """Phase 6.4 — anomalie de crawl Googlebot vs baseline saisonnière.

    On compare le volume du jour le plus récent à la moyenne des mêmes
    jours de semaine passés. Pour rester comparable quand le dernier
    jour est partiel (bord de fenêtre, cf. 6.3), on tronque chaque jour
    de baseline aux mêmes heures que le jour observé (0..heure_max).

    Déclenche si le jour observé chute d'au moins ``threshold``
    écarts-types sous la moyenne de sa baseline. ``value`` = z-score.
    """
    sql = f"""
        SELECT CAST(ts AS DATE) AS d, hour, COUNT(*) AS n
        FROM log_hits
        WHERE bot_family = 'googlebot'{_and_seg(seg_where)}
        GROUP BY 1, 2
        """  # noqa: S608
    rows = query(session_id, sql, tuple(seg_params or []))
    if not rows:
        return EvaluationResult(
            rule_id=rule.id,
            triggered=False,
            value=None,
            sample_size=0,
            reason="no googlebot hits",
            payload={"session_id": session_id},
        )

    # counts_by_day[date] = {hour: n} ; total_by_day[date] = somme.
    counts_by_day: dict[Any, dict[int, int]] = {}
    for d, hour, n in rows:
        counts_by_day.setdefault(d, {})[int(hour)] = int(n)

    observed_day = max(counts_by_day)
    observed_hours = counts_by_day[observed_day]
    observed_max_hour = max(observed_hours)
    observed_count = sum(observed_hours.values())

    weekday = observed_day.weekday()
    baseline: list[int] = []
    for day, hours in counts_by_day.items():
        if day == observed_day or day.weekday() != weekday:
            continue
        # Troncature à la même plage horaire que le jour observé pour
        # neutraliser la partialité de bord de fenêtre.
        baseline.append(sum(n for h, n in hours.items() if h <= observed_max_hour))

    required = max(rule.min_sample_size, _MIN_BASELINE_DAYS)
    base_payload: dict[str, Any] = {
        "session_id": session_id,
        "observed_day": str(observed_day),
        "observed_count": observed_count,
        "observed_max_hour": observed_max_hour,
        "weekday": weekday,
        "baseline_days": len(baseline),
    }
    if len(baseline) < required:
        return EvaluationResult(
            rule_id=rule.id,
            triggered=False,
            value=None,
            sample_size=len(baseline),
            reason=f"insufficient_baseline days={len(baseline)} required={required}",
            payload=base_payload,
        )

    mean = sum(baseline) / len(baseline)
    variance = sum((x - mean) ** 2 for x in baseline) / (len(baseline) - 1)
    std = math.sqrt(variance)
    base_payload |= {
        "baseline_mean": round(mean, 2),
        "baseline_std": round(std, 2),
    }

    if std == 0:
        # Baseline parfaitement stable : pas de z-score exploitable. On
        # déclenche uniquement sur une chute franche (< 50% de la moyenne).
        triggered = mean > 0 and observed_count < mean * 0.5
        drop_pct = round(100 * (mean - observed_count) / mean, 1) if mean else 0.0
        return EvaluationResult(
            rule_id=rule.id,
            triggered=triggered,
            value=float(observed_count),
            sample_size=len(baseline),
            reason=f"std=0 observed={observed_count} mean={mean}",
            payload={**base_payload, "drop_pct": drop_pct, "zscore": None},
        )

    z = (observed_count - mean) / std
    triggered = observed_count < mean and z <= -rule.threshold
    drop_pct = round(100 * (mean - observed_count) / mean, 1) if mean else 0.0
    return EvaluationResult(
        rule_id=rule.id,
        triggered=triggered,
        value=round(z, 2),
        sample_size=len(baseline),
        reason=f"zscore={z:.2f} threshold=-{rule.threshold} observed={observed_count} mean={mean:.1f}",
        payload={**base_payload, "zscore": round(z, 2), "drop_pct": drop_pct},
    )


# ---------------------------------------------------------------------------
# Trigger persistence + delivery
# ---------------------------------------------------------------------------


def _record_trigger(
    rule: AlertRule,
    result: EvaluationResult,
    *,
    delivery_status: str | None = None,
) -> AlertTrigger:
    tid = str(uuidlib.uuid4())
    now = _now_iso()
    payload = {
        "rule_id": rule.id,
        "rule_name": rule.name,
        "kind": rule.kind,
        "threshold": rule.threshold,
        "value": result.value,
        "sample_size": result.sample_size,
        **result.payload,
    }
    with _conn() as c:
        c.execute(
            """
            INSERT INTO alert_triggers (
                id, rule_id, fired_at, value, payload_json, delivery_status
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (tid, rule.id, now, result.value, json.dumps(payload), delivery_status),
        )
        c.execute(
            """
            UPDATE alert_rules
            SET last_value = ?, last_triggered_at = ?, last_evaluated_at = ?,
                last_state = 'firing', updated_at = ?
            WHERE id = ?
            """,
            (result.value, now, now, now, rule.id),
        )
    return AlertTrigger(
        id=tid,
        rule_id=rule.id,
        fired_at=now,
        value=result.value,
        payload=payload,
        delivery_status=delivery_status,
    )


def update_trigger_delivery(trigger_id: str, *, delivery_status: str) -> None:
    """Patch ``delivery_status`` d'un trigger existant. Utilisé par la
    task Celery ``alerts.deliver`` quand la livraison est asynchrone :
    le trigger est créé en ``queued``, puis le worker écrit le statut
    final (``ok:200`` / ``failed:...``).
    """
    with _conn() as c:
        c.execute(
            "UPDATE alert_triggers SET delivery_status = ? WHERE id = ?",
            (delivery_status, trigger_id),
        )


def _update_evaluated_only(rule: AlertRule, result: EvaluationResult) -> None:
    """Met à jour ``last_evaluated_at`` + ``last_value`` sans créer de trigger."""
    now = _now_iso()
    with _conn() as c:
        c.execute(
            """
            UPDATE alert_rules
            SET last_evaluated_at = ?, last_value = ?, updated_at = ?
            WHERE id = ?
            """,
            (now, result.value, now, rule.id),
        )


def _resolve_and_notify(rule: AlertRule, result: EvaluationResult) -> str | None:
    """T-B-53 — transition firing -> ok avec event ``alert.resolved``.

    CAS sur ``last_state = 'firing'`` pour rester concurrent-safe : si un
    autre worker a déjà reset (ex. eval manuelle + tick beat parallèles),
    on ne re-notifie pas. Retourne le ``delivery_status`` du webhook, ou
    None si le claim a été perdu.
    """
    now = _now_iso()
    with _conn() as c:
        # Résolution auto : efface aussi l'accusé (phase 6.4) — une
        # prochaine occurrence doit re-notifier.
        cur = c.execute(
            "UPDATE alert_rules SET last_state = 'ok', last_value = ?, "
            "last_evaluated_at = ?, acked_at = NULL, acked_by = NULL, updated_at = ? "
            "WHERE id = ? AND last_state = 'firing'",
            (result.value, now, now, rule.id),
        )
        if cur.rowcount == 0:
            return None
    payload = {
        "rule_id": rule.id,
        "rule_name": rule.name,
        "kind": rule.kind,
        "threshold": rule.threshold,
        "value": result.value,
        "sample_size": result.sample_size,
        "resolved_at": now,
        "state": "resolved",
        **result.payload,
    }
    try:
        status = _deliver(rule, payload, event="alert.resolved")
    except Exception as exc:
        log.warning("alerts.resolve_delivery_failed", rule_id=rule.id, error=str(exc))
        return f"failed:{exc!s}"[:200]
    log.info(
        "alerts.resolved",
        rule_id=rule.id,
        rule_name=rule.name,
        value=result.value,
        delivery_status=status,
    )
    return status


def _is_in_cooldown(rule: AlertRule) -> bool:
    if not rule.last_triggered_at or rule.cooldown_minutes <= 0:
        return False
    try:
        last = datetime.fromisoformat(rule.last_triggered_at.replace("Z", "+00:00"))
    except ValueError:
        return False
    return datetime.now(UTC) - last < timedelta(minutes=rule.cooldown_minutes)


def _deliver(
    rule: AlertRule,
    payload: dict[str, Any],
    *,
    event_id: str | None = None,
    event: str = "alert.fired",
) -> str:
    """Délivre le payload via webhook_url direct (fire-and-forget).

    Retourne ``"ok"`` / ``"skipped"`` / ``"failed:<reason>"``. Si
    ``webhook_id`` est défini, on délègue à ``services.webhooks`` (qui
    réessaie).

    ``event_id`` : si fourni, propagé en header ``X-Logs-Analyzer-Event-Id``
    pour l'idempotency côté receiver. Le caller (deliver_alert task) doit
    passer le ``trigger_id`` pour que les retries Celery aient un id stable.

    ``event`` : nom de l'event ; ``alert.fired`` par défaut (chemin standard
    quand une rule passe sous le seuil → firing), ``alert.resolved`` pour
    la transition firing -> ok (T-B-53).
    """
    if rule.webhook_id:
        # Cible directement le webhook spécifié — pas le fan-out projet
        # qui livrait à tous les webhooks abonnés à ``alert.fired`` et
        # doublait la livraison à chaque retry Celery.
        try:
            from logs_analyzer.services.webhooks import (
                deliver_to_webhook,
                get_webhook,
            )

            wh = get_webhook(rule.webhook_id)
            if wh is None:
                # Webhook supprimé après la création de la rule (orphan).
                return "failed:webhook_deleted"
            if rule.project_id is not None and wh.project_id != rule.project_id:
                return "failed:webhook_project_mismatch"
            code, err = deliver_to_webhook(wh, event=event, payload=payload, event_id=event_id)
            if err:
                return f"failed:{err}"[:200]
            if code is not None and code < 500:
                return f"ok:{code}"
            return f"failed:http_{code}"
        except Exception as exc:
            log.warning("alerts.webhook_delivery_failed", error=str(exc))
            return f"failed:{exc!s}"[:200]
    if rule.webhook_url:
        import httpx

        if is_url_blocked(rule.webhook_url):
            return "failed:ssrf-blocked"
        eid = event_id or str(uuidlib.uuid4())
        try:
            with httpx.Client(timeout=10.0) as c:
                resp = c.post(
                    rule.webhook_url,
                    json={"event": event, "data": payload},
                    headers={
                        "X-Logs-Analyzer-Event-Id": eid,
                        "X-Logs-Analyzer-Event": event,
                    },
                )
            return f"ok:{resp.status_code}" if resp.is_success else f"failed:{resp.status_code}"
        except Exception as exc:
            log.warning("alerts.webhook_delivery_failed", error=str(exc))
            return f"failed:{exc!s}"[:200]
    return "skipped:no_channel"


def _claim_fire(rule: AlertRule) -> bool:
    """Compare-and-swap : pose ``last_triggered_at = now()`` SI personne
    d'autre ne l'a fait dans la fenêtre de cooldown. Retourne True si on
    a gagné le claim (et donc qu'on doit fire), False sinon.

    Pattern utilisé pour rendre `evaluate_and_fire` concurrent-safe : si
    deux beat workers évaluent la même règle en parallèle, OU si un
    appel manuel ``/alerts/{id}/evaluate`` arrive pendant le tick beat,
    un seul des deux UPDATE matchera la WHERE clause — l'autre verra
    rowcount=0 et passera son tour. Évite la double notification webhook
    + le double trigger row.
    """
    now = _now_iso()
    with _conn() as c:
        if rule.cooldown_minutes <= 0:
            # Sans cooldown : on claim si last_triggered_at n'a pas changé
            # depuis qu'on a lu la row (CAS classique).
            if rule.last_triggered_at is None:
                cur = c.execute(
                    "UPDATE alert_rules SET last_triggered_at = ?, updated_at = ? "
                    "WHERE id = ? AND last_triggered_at IS NULL",
                    (now, now, rule.id),
                )
            else:
                cur = c.execute(
                    "UPDATE alert_rules SET last_triggered_at = ?, updated_at = ? "
                    "WHERE id = ? AND last_triggered_at = ?",
                    (now, now, rule.id, rule.last_triggered_at),
                )
        else:
            # Avec cooldown : on claim si soit jamais fired, soit le dernier
            # fire est plus vieux que le cooldown. Évite à la fois la race
            # initiale et le re-fire pendant cooldown.
            cutoff = (datetime.now(UTC) - timedelta(minutes=rule.cooldown_minutes)).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
            cur = c.execute(
                "UPDATE alert_rules SET last_triggered_at = ?, updated_at = ? "
                "WHERE id = ? AND ("
                "  last_triggered_at IS NULL OR last_triggered_at < ?"
                ")",
                (now, now, rule.id, cutoff),
            )
        return cur.rowcount > 0


def evaluate_and_fire(
    rule: AlertRule, *, async_delivery: bool = False
) -> tuple[EvaluationResult, AlertTrigger | None]:
    """Évalue ``rule`` et fire si triggered + claim atomique gagné.

    Met toujours à jour ``last_evaluated_at`` même si pas triggered.
    Retourne ``(result, trigger or None)``.

    Concurrent-safety : le claim sur ``last_triggered_at`` est CAS — deux
    ticks/évaluations parallèles ne firent qu'une seule fois. Le claim
    inclut aussi le contrôle cooldown (atomique avec le fire), donc le
    check séparé ``_is_in_cooldown`` est devenu redondant côté CAS mais
    reste pour exit-early lisible.

    Si ``async_delivery=True``, le trigger est créé avec
    ``delivery_status="queued"`` et la livraison réelle est dispatchée
    via Celery (``logs_analyzer.alerts.deliver``). Préserve la latence
    du tick beat sur N règles : la livraison HTTP (10s timeout × N) ne
    bloque plus le tick suivant. En mode eager (tests), la task tourne
    sync — comportement identique au mode legacy.

    Par défaut ``async_delivery=False`` pour préserver le retour de
    ``/alerts/{id}/evaluate`` qui doit renvoyer le statut HTTP final.
    """
    result = evaluate_rule(rule)
    if not result.triggered:
        # T-B-53 — si la règle était en ``firing``, transition vers ``ok``
        # avec un event ``alert.resolved``. Sinon (state déjà ok), simple
        # update de ``last_evaluated_at``. Le CAS dans _resolve_and_notify
        # évite la double notification quand deux workers évaluent en //.
        if rule.last_state == "firing":
            _resolve_and_notify(rule, result)
        else:
            _update_evaluated_only(rule, result)
        return result, None
    # Phase 6.4 étape 2 — accusé de réception : une règle déjà firing et
    # acquittée reste firing mais ne re-notifie plus (suppression de
    # bruit) jusqu'à résolution, qui efface l'accusé.
    if rule.last_state == "firing" and rule.acked_at:
        log.info("alerts.acked_suppress", rule_id=rule.id, acked_by=rule.acked_by)
        _update_evaluated_only(rule, result)
        return result, None
    if _is_in_cooldown(rule):
        log.info(
            "alerts.cooldown_skip",
            rule_id=rule.id,
            last_triggered_at=rule.last_triggered_at,
        )
        _update_evaluated_only(rule, result)
        return result, None
    # Atomic claim — si on perd, on n'envoie pas de webhook et on
    # n'enregistre pas de trigger (un autre worker s'en charge).
    if not _claim_fire(rule):
        log.info(
            "alerts.claim_lost",
            rule_id=rule.id,
            last_triggered_at=rule.last_triggered_at,
        )
        _update_evaluated_only(rule, result)
        return result, None
    payload = {**result.payload, "rule_name": rule.name}
    if async_delivery:
        # Insert le trigger immédiatement en "queued", la task Celery
        # patchera delivery_status post-livraison.
        trigger = _record_trigger(rule, result, delivery_status="queued")
        try:
            from logs_analyzer.tasks.alerts_task import deliver_alert

            deliver_alert.delay(rule.id, trigger.id, payload)
        except Exception as exc:
            # Broker down : ne laisse pas un trigger queued à vie.
            log.warning(
                "alerts.dispatch_failed",
                rule_id=rule.id,
                trigger_id=trigger.id,
                error=str(exc),
            )
            update_trigger_delivery(
                trigger.id,
                delivery_status=f"failed:dispatch:{type(exc).__name__}",
            )
            trigger.delivery_status = f"failed:dispatch:{type(exc).__name__}"
        log.info(
            "alerts.fired_async",
            rule_id=rule.id,
            rule_name=rule.name,
            value=result.value,
            trigger_id=trigger.id,
        )
        return result, trigger
    delivery = _deliver(rule, payload)
    trigger = _record_trigger(rule, result, delivery_status=delivery)
    log.info(
        "alerts.fired",
        rule_id=rule.id,
        rule_name=rule.name,
        value=result.value,
        delivery=delivery,
    )
    return result, trigger
