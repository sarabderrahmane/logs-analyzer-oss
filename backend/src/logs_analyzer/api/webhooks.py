"""T-B-52 — Router webhooks (Slack/Teams/HTTP avec HMAC signature)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status

from logs_analyzer import audit
from logs_analyzer.api._dependencies import principal_has_scope
from logs_analyzer.api._openapi import responses_404_409_422
from logs_analyzer.api._rbac import require_scope
from logs_analyzer.middleware.auth import request_principal
from logs_analyzer.schemas.webhooks import (
    WebhookCreate,
    WebhookDeleted,
    WebhookRead,
    WebhookTrigger,
    WebhookTriggered,
)
from logs_analyzer.services import tenancy, webhooks

router = APIRouter(tags=["webhooks"], responses=responses_404_409_422)


@router.post(
    "/projects/{project_ref}/webhooks",
    response_model=WebhookRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crée un webhook scopé au projet (T-B-52).",
    dependencies=[Depends(require_scope("webhook:write"))],
)
async def create_webhook(
    request: Request,
    project_ref: str,
    payload: WebhookCreate,
) -> WebhookRead:
    p = tenancy.get_project(project_ref)
    if p is None:
        raise HTTPException(status_code=404, detail=f"project not found: {project_ref}")
    _ensure_project_access(request, p, "webhook:write")
    try:
        w = webhooks.create_webhook(
            project_id=p.id,
            url=payload.url,
            kind=payload.kind,
            secret=payload.secret,
            events=list(payload.events),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit.record(
        action="webhook.create",
        target_type="webhook",
        target_id=w.id,
        payload={"project_id": p.id, "kind": w.kind, "url": w.url},
    )
    return WebhookRead(**webhooks.webhook_to_dict(w))


@router.get(
    "/projects/{project_ref}/webhooks",
    response_model=list[WebhookRead],
    summary="Liste les webhooks du projet.",
)
async def list_project_webhooks(request: Request, project_ref: str) -> list[WebhookRead]:
    p = tenancy.get_project(project_ref)
    if p is None:
        raise HTTPException(status_code=404, detail=f"project not found: {project_ref}")
    _ensure_project_access(request, p, "webhook:read")
    return [WebhookRead(**webhooks.webhook_to_dict(w)) for w in webhooks.list_webhooks(p.id)]


@router.delete(
    "/webhooks/{webhook_id}",
    response_model=WebhookDeleted,
    summary="Supprime un webhook.",
    dependencies=[Depends(require_scope("webhook:write"))],
)
async def delete_webhook(request: Request, webhook_id: str) -> WebhookDeleted:
    existing = webhooks.get_webhook(webhook_id)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"webhook not found: {webhook_id}")
    _ensure_webhook_access(request, existing, "webhook:write")
    if not webhooks.delete_webhook(webhook_id):
        raise HTTPException(status_code=404, detail=f"webhook not found: {webhook_id}")
    audit.record(
        action="webhook.delete",
        target_type="webhook",
        target_id=webhook_id,
        payload={},
    )
    return WebhookDeleted(webhook_id=webhook_id)


@router.post(
    "/webhooks/{webhook_id}/trigger",
    response_model=WebhookTriggered,
    summary="Déclenche manuellement un webhook (test). Pas de retry.",
    dependencies=[Depends(require_scope("webhook:write"))],
)
async def trigger_webhook(
    request: Request,
    webhook_id: str,
    body: WebhookTrigger,
) -> WebhookTriggered:
    w = webhooks.get_webhook(webhook_id)
    if w is None:
        raise HTTPException(status_code=404, detail=f"webhook not found: {webhook_id}")
    _ensure_webhook_access(request, w, "webhook:write")
    results = webhooks.deliver_event(
        project_id=w.project_id,
        event=body.event,
        payload=body.payload,
    )
    # Filtrer le webhook ciblé
    matching = [r for r in results if r[0] == webhook_id]
    if not matching:
        # Webhook désactivé ou n'écoute pas l'event ; on retourne quand même OK
        return WebhookTriggered(webhook_id=webhook_id, status_code=None, error="not-emitted")
    wid, code, err = matching[0]
    return WebhookTriggered(webhook_id=wid, status_code=code, error=err)


def _ensure_project_access(
    request: Request,
    project: tenancy.Project,
    required_scope: str,
) -> None:
    principal = request_principal(request)
    if principal is None or principal.get("kind") == "static_api_key":
        return
    if not principal_has_scope(principal, required_scope):
        raise HTTPException(status_code=403, detail=f"missing scope: {required_scope}")
    if principal.get("project_id") != project.id:
        raise HTTPException(status_code=404, detail=f"project not found: {project.slug}")


def _ensure_webhook_access(
    request: Request,
    webhook: webhooks.Webhook,
    required_scope: str,
) -> None:
    principal = request_principal(request)
    if principal is None or principal.get("kind") == "static_api_key":
        return
    if not principal_has_scope(principal, required_scope):
        raise HTTPException(status_code=403, detail=f"missing scope: {required_scope}")
    if principal.get("project_id") != webhook.project_id:
        raise HTTPException(status_code=404, detail=f"webhook not found: {webhook.id}")
