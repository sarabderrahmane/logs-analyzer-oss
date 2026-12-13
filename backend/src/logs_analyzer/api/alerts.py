"""Router /alerts — Phase F.

Endpoints :
- ``GET    /alerts``                   — liste des règles.
- ``POST   /alerts``                   — crée une règle.
- ``GET    /alerts/{id}``              — détail (rule + N derniers triggers).
- ``PATCH  /alerts/{id}``              — modifie partiellement.
- ``DELETE /alerts/{id}``              — supprime.
- ``GET    /alerts/{id}/triggers``     — historique complet (paginé limit=50).
- ``POST   /alerts/{id}/evaluate``     — évalue immédiatement (utile UI/tests).
"""

from __future__ import annotations

from typing import Any

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from logs_analyzer import audit, metadata
from logs_analyzer.api._dependencies import principal_has_scope
from logs_analyzer.api._openapi import responses_404_422
from logs_analyzer.api._rbac import require_scope
from logs_analyzer.middleware.auth import request_principal
from logs_analyzer.schemas.alerts import (
    AlertEvaluateResponse,
    AlertRuleCreate,
    AlertRulePatch,
    AlertRuleRead,
    AlertRulesResponse,
    AlertTriggerRead,
)
from logs_analyzer.services import webhooks
from logs_analyzer.services.alerts import (
    SUPPORTED_KINDS,
    AlertRule,
    ack_rule,
    create_rule,
    delete_rule,
    evaluate_and_fire,
    get_rule,
    list_rules,
    list_triggers,
    resolve_rule_manually,
    unack_rule,
    update_rule,
)

log = structlog.get_logger()


router = APIRouter(
    prefix="/alerts",
    tags=["alerts"],
    responses=responses_404_422,
)


def _rule_to_read(rule: Any) -> AlertRuleRead:
    return AlertRuleRead(**rule.to_dict())


@router.get(
    "",
    response_model=AlertRulesResponse,
    summary="Liste les règles d'alerte",
)
async def get_rules(request: Request) -> AlertRulesResponse:
    project_id = _ensure_alert_scope(request, "alert:read")
    rules = list_rules(project_id=project_id)
    return AlertRulesResponse(items=[_rule_to_read(r) for r in rules])


@router.post(
    "",
    response_model=AlertRuleRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crée une règle d'alerte",
    dependencies=[Depends(require_scope("alert:write"))],
)
async def post_rule(request: Request, payload: AlertRuleCreate) -> AlertRuleRead:
    if payload.kind not in SUPPORTED_KINDS:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported kind {payload.kind!r}. Allowed: {sorted(SUPPORTED_KINDS)}",
        )
    fields = payload.model_dump()
    fields["project_id"] = _alert_target_project_id(
        request,
        fields.get("project_id"),
        fields.get("target_session_id"),
        fields.get("webhook_id"),
        "alert:write",
    )
    try:
        rule = create_rule(**fields)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit.record(
        action="alert.create",
        target_type="alert_rule",
        target_id=rule.id,
        payload={"name": rule.name, "kind": rule.kind},
    )
    return _rule_to_read(rule)


@router.get(
    "/{rule_id}",
    response_model=dict,
    summary="Détail d'une règle + derniers triggers",
)
async def get_one(request: Request, rule_id: str) -> dict[str, Any]:
    rule = get_rule(rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail=f"alert rule not found: {rule_id}")
    _ensure_rule_access(request, rule, "alert:read")
    triggers = list_triggers(rule_id, limit=50)
    return {
        "rule": _rule_to_read(rule).model_dump(),
        "triggers": [AlertTriggerRead(**t.to_dict()).model_dump() for t in triggers],
    }


@router.patch(
    "/{rule_id}",
    response_model=AlertRuleRead,
    summary="Met à jour partiellement une règle",
    dependencies=[Depends(require_scope("alert:write"))],
)
async def patch_one(request: Request, rule_id: str, payload: AlertRulePatch) -> AlertRuleRead:
    existing = get_rule(rule_id)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"alert rule not found: {rule_id}")
    _ensure_rule_access(request, existing, "alert:write")
    fields = payload.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(status_code=422, detail="empty patch")
    if {"project_id", "target_session_id", "webhook_id"} & set(fields):
        fields["project_id"] = _alert_target_project_id(
            request,
            fields.get("project_id", existing.project_id),
            fields.get("target_session_id", existing.target_session_id),
            fields.get("webhook_id", existing.webhook_id),
            "alert:write",
        )
    try:
        rule = update_rule(rule_id, **fields)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    assert rule is not None
    audit.record(
        action="alert.patch",
        target_type="alert_rule",
        target_id=rule_id,
        payload=fields,
    )
    return _rule_to_read(rule)


@router.delete(
    "/{rule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Supprime une règle",
    dependencies=[Depends(require_scope("alert:write"))],
)
async def delete_one(request: Request, rule_id: str) -> None:
    existing = get_rule(rule_id)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"alert rule not found: {rule_id}")
    _ensure_rule_access(request, existing, "alert:write")
    if not delete_rule(rule_id):
        raise HTTPException(status_code=404, detail=f"alert rule not found: {rule_id}")
    audit.record(
        action="alert.delete",
        target_type="alert_rule",
        target_id=rule_id,
        payload={},
    )


@router.get(
    "/{rule_id}/triggers",
    response_model=list[AlertTriggerRead],
    summary="Historique des déclenchements (limite 50 par défaut)",
)
async def get_triggers(
    request: Request,
    rule_id: str,
    limit: int = Query(default=50, ge=1, le=500),
) -> list[AlertTriggerRead]:
    rule = get_rule(rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail=f"alert rule not found: {rule_id}")
    _ensure_rule_access(request, rule, "alert:read")
    triggers = list_triggers(rule_id, limit=limit)
    return [AlertTriggerRead(**t.to_dict()) for t in triggers]


@router.post(
    "/{rule_id}/evaluate",
    response_model=AlertEvaluateResponse,
    summary="Évalue immédiatement la règle (test/manuel) — fire si match",
    dependencies=[Depends(require_scope("alert:write"))],
)
async def post_evaluate(request: Request, rule_id: str) -> AlertEvaluateResponse:
    rule = get_rule(rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail=f"alert rule not found: {rule_id}")
    _ensure_rule_access(request, rule, "alert:write")
    result, trigger = evaluate_and_fire(rule)
    return AlertEvaluateResponse(
        rule_id=result.rule_id,
        triggered=result.triggered,
        value=result.value,
        sample_size=result.sample_size,
        reason=result.reason,
        payload=result.payload,
        delivered=trigger is not None,
        delivery_status=trigger.delivery_status if trigger else None,
    )


@router.post(
    "/{rule_id}/ack",
    response_model=AlertRuleRead,
    summary="Phase 6.4 — accuse réception : silence les re-notifications",
    dependencies=[Depends(require_scope("alert:write"))],
)
async def post_ack(request: Request, rule_id: str) -> AlertRuleRead:
    rule = get_rule(rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail=f"alert rule not found: {rule_id}")
    _ensure_rule_access(request, rule, "alert:write")
    updated = ack_rule(rule_id, actor=audit.current_actor.get())
    assert updated is not None
    audit.record(action="alert.ack", target_type="alert_rule", target_id=rule_id, payload={})
    return _rule_to_read(updated)


@router.delete(
    "/{rule_id}/ack",
    response_model=AlertRuleRead,
    summary="Phase 6.4 — retire l'accusé de réception",
    dependencies=[Depends(require_scope("alert:write"))],
)
async def delete_ack(request: Request, rule_id: str) -> AlertRuleRead:
    rule = get_rule(rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail=f"alert rule not found: {rule_id}")
    _ensure_rule_access(request, rule, "alert:write")
    updated = unack_rule(rule_id)
    assert updated is not None
    return _rule_to_read(updated)


@router.post(
    "/{rule_id}/resolve",
    response_model=AlertRuleRead,
    summary="Phase 6.4 — résolution manuelle : force firing → ok",
    dependencies=[Depends(require_scope("alert:write"))],
)
async def post_resolve(request: Request, rule_id: str) -> AlertRuleRead:
    rule = get_rule(rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail=f"alert rule not found: {rule_id}")
    _ensure_rule_access(request, rule, "alert:write")
    updated = resolve_rule_manually(rule_id, actor=audit.current_actor.get())
    assert updated is not None
    audit.record(action="alert.resolve", target_type="alert_rule", target_id=rule_id, payload={})
    return _rule_to_read(updated)


def _ensure_alert_scope(request: Request, required_scope: str) -> str | None:
    principal = request_principal(request)
    if principal is None or principal.get("kind") == "static_api_key":
        return None
    if not principal_has_scope(principal, required_scope):
        raise HTTPException(status_code=403, detail=f"missing scope: {required_scope}")
    project_id = principal.get("project_id")
    return str(project_id) if project_id else None


def _session_project_id(session_id: str | None) -> str | None:
    if not session_id:
        return None
    session = metadata.get_session(session_id)
    return session.project_id if session is not None else None


def _webhook_project_id(webhook_id: str | None) -> str | None:
    if not webhook_id:
        return None
    webhook = webhooks.get_webhook(webhook_id)
    return webhook.project_id if webhook is not None else None


def _alert_target_project_id(
    request: Request,
    project_id: str | None,
    session_id: str | None,
    webhook_id: str | None,
    required_scope: str,
) -> str | None:
    principal_project_id = _ensure_alert_scope(request, required_scope)
    if principal_project_id is None:
        return project_id

    session_project_id = _session_project_id(session_id)
    if session_id and session_project_id is None:
        raise HTTPException(status_code=404, detail="alert rule not found")
    webhook_project_id = _webhook_project_id(webhook_id)
    if webhook_id and webhook_project_id is None:
        raise HTTPException(status_code=404, detail="alert rule not found")

    requested_ids = {pid for pid in (project_id, session_project_id, webhook_project_id) if pid}
    if requested_ids and requested_ids != {principal_project_id}:
        raise HTTPException(status_code=404, detail="alert rule not found")
    return principal_project_id


def _rule_project_id(rule: AlertRule) -> str | None:
    return rule.project_id or _session_project_id(rule.target_session_id)


def _ensure_rule_access(
    request: Request,
    rule: AlertRule,
    required_scope: str,
) -> None:
    principal_project_id = _ensure_alert_scope(request, required_scope)
    if principal_project_id is None:
        return
    if _rule_project_id(rule) != principal_project_id:
        raise HTTPException(status_code=404, detail=f"alert rule not found: {rule.id}")
