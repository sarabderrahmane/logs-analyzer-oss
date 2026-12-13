"""Router /dashboards — Phase G : persistence serveur + share token.

Endpoints :
- ``GET    /dashboards``            — liste (filtre project_id / session_id).
- ``POST   /dashboards``            — crée un dashboard.
- ``GET    /dashboards/{id}``       — lecture.
- ``PATCH  /dashboards/{id}``       — modifie partiellement.
- ``DELETE /dashboards/{id}``       — supprime.
- ``POST   /dashboards/{id}/share`` — génère/rotate share_token.
- ``DELETE /dashboards/{id}/share`` — révoque le token.
- ``GET    /public/dashboards/{token}`` — lecture publique (read-only).
"""

from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from logs_analyzer import audit, metadata
from logs_analyzer.api._dependencies import principal_has_scope
from logs_analyzer.api._openapi import responses_404_422
from logs_analyzer.api._rbac import require_scope
from logs_analyzer.middleware.auth import request_principal
from logs_analyzer.schemas.dashboards import (
    DashboardCreate,
    DashboardPatch,
    DashboardPublicRead,
    DashboardRead,
    DashboardShareResponse,
    DashboardsResponse,
)
from logs_analyzer.services.dashboards import (
    create_dashboard,
    delete_dashboard,
    get_by_share_token,
    get_dashboard,
    list_dashboards,
    revoke_share_token,
    rotate_share_token,
    update_dashboard,
)

log = structlog.get_logger()


router = APIRouter(
    prefix="/dashboards",
    tags=["dashboards"],
    responses=responses_404_422,
)


public_router = APIRouter(
    prefix="/public/dashboards",
    tags=["dashboards"],
)


@router.get(
    "",
    response_model=DashboardsResponse,
    summary="Liste les dashboards (filtre optionnel project_id / session_id)",
)
async def get_list(
    request: Request,
    project_id: str | None = Query(default=None),
    session_id: str | None = Query(default=None),
) -> DashboardsResponse:
    project_id, session_id = _dashboard_list_scope(request, project_id, session_id)
    items = list_dashboards(project_id=project_id, session_id=session_id)
    return DashboardsResponse(
        items=[DashboardRead(**d.to_dict()) for d in items],
    )


@router.post(
    "",
    response_model=DashboardRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crée un dashboard serveur (remplace le localStorage)",
    dependencies=[Depends(require_scope("dashboard:write"))],
)
async def post_create(request: Request, payload: DashboardCreate) -> DashboardRead:
    project_id = _dashboard_target_project_id(
        request,
        payload.project_id,
        payload.session_id,
        "dashboard:write",
    )
    try:
        d = create_dashboard(
            name=payload.name,
            layout=payload.layout,
            project_id=project_id,
            session_id=payload.session_id,
            slug=payload.slug,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit.record(
        action="dashboard.create",
        target_type="dashboard",
        target_id=d.id,
        payload={"name": d.name, "session_id": d.session_id, "project_id": d.project_id},
    )
    return DashboardRead(**d.to_dict())


@router.get(
    "/{dashboard_id}",
    response_model=DashboardRead,
    summary="Lit un dashboard",
)
async def get_one(request: Request, dashboard_id: str) -> DashboardRead:
    d = get_dashboard(dashboard_id)
    if d is None:
        raise HTTPException(status_code=404, detail=f"dashboard not found: {dashboard_id}")
    _ensure_dashboard_access(request, d, "dashboard:read")
    return DashboardRead(**d.to_dict())


@router.patch(
    "/{dashboard_id}",
    response_model=DashboardRead,
    summary="Met à jour partiellement un dashboard",
    dependencies=[Depends(require_scope("dashboard:write"))],
)
async def patch_one(request: Request, dashboard_id: str, payload: DashboardPatch) -> DashboardRead:
    existing = get_dashboard(dashboard_id)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"dashboard not found: {dashboard_id}")
    _ensure_dashboard_access(request, existing, "dashboard:write")
    fields = payload.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(status_code=422, detail="empty patch")
    if "project_id" in fields or "session_id" in fields:
        fields["project_id"] = _dashboard_target_project_id(
            request,
            fields.get("project_id", existing.project_id),
            fields.get("session_id", existing.session_id),
            "dashboard:write",
        )
    try:
        d = update_dashboard(dashboard_id, **fields)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    assert d is not None
    audit.record(
        action="dashboard.patch",
        target_type="dashboard",
        target_id=dashboard_id,
        payload=fields,
    )
    return DashboardRead(**d.to_dict())


@router.delete(
    "/{dashboard_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Supprime un dashboard",
    dependencies=[Depends(require_scope("dashboard:write"))],
)
async def delete_one(request: Request, dashboard_id: str) -> None:
    existing = get_dashboard(dashboard_id)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"dashboard not found: {dashboard_id}")
    _ensure_dashboard_access(request, existing, "dashboard:write")
    if not delete_dashboard(dashboard_id):
        raise HTTPException(status_code=404, detail=f"dashboard not found: {dashboard_id}")
    audit.record(
        action="dashboard.delete",
        target_type="dashboard",
        target_id=dashboard_id,
        payload={},
    )


@router.post(
    "/{dashboard_id}/share",
    response_model=DashboardShareResponse,
    summary="Génère ou tourne le share_token (lien public lecture seule)",
    dependencies=[Depends(require_scope("dashboard:write"))],
)
async def post_share(request: Request, dashboard_id: str) -> DashboardShareResponse:
    existing = get_dashboard(dashboard_id)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"dashboard not found: {dashboard_id}")
    _ensure_dashboard_access(request, existing, "dashboard:write")
    d = rotate_share_token(dashboard_id)
    if d is None:
        raise HTTPException(status_code=404, detail=f"dashboard not found: {dashboard_id}")
    audit.record(
        action="dashboard.share_rotate",
        target_type="dashboard",
        target_id=dashboard_id,
        payload={},
    )
    share_url = f"/public/dashboards/{d.share_token}" if d.share_token else None
    return DashboardShareResponse(id=d.id, share_token=d.share_token, share_url=share_url)


@router.delete(
    "/{dashboard_id}/share",
    response_model=DashboardShareResponse,
    summary="Révoque le share_token",
    dependencies=[Depends(require_scope("dashboard:write"))],
)
async def delete_share(request: Request, dashboard_id: str) -> DashboardShareResponse:
    existing = get_dashboard(dashboard_id)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"dashboard not found: {dashboard_id}")
    _ensure_dashboard_access(request, existing, "dashboard:write")
    d = revoke_share_token(dashboard_id)
    if d is None:
        raise HTTPException(status_code=404, detail=f"dashboard not found: {dashboard_id}")
    audit.record(
        action="dashboard.share_revoke",
        target_type="dashboard",
        target_id=dashboard_id,
        payload={},
    )
    return DashboardShareResponse(id=d.id, share_token=None, share_url=None)


@public_router.get(
    "/{token}",
    response_model=DashboardPublicRead,
    summary="Accès public lecture seule via share_token",
)
async def get_public(token: str) -> DashboardPublicRead:
    if not token or len(token) < 16 or len(token) > 200:
        raise HTTPException(status_code=404, detail="invalid token")
    d = get_by_share_token(token)
    if d is None:
        raise HTTPException(status_code=404, detail="dashboard not found")
    return DashboardPublicRead(
        id=d.id,
        name=d.name,
        slug=d.slug,
        layout=d.layout,
        project_id=d.project_id,
        session_id=d.session_id,
        created_at=d.created_at,
        updated_at=d.updated_at,
    )


def _session_project_id(session_id: str | None) -> str | None:
    if not session_id:
        return None
    session = metadata.get_session(session_id)
    return session.project_id if session is not None else None


def _principal_project_id(request: Request) -> str | None:
    principal = request_principal(request)
    if principal and principal.get("kind") == "project_api_key":
        project_id = principal.get("project_id")
        return str(project_id) if project_id else None
    return None


def _ensure_dashboard_scope(request: Request, required_scope: str) -> str | None:
    principal = request_principal(request)
    if principal is None or principal.get("kind") == "static_api_key":
        return None
    if not principal_has_scope(principal, required_scope):
        raise HTTPException(status_code=403, detail=f"missing scope: {required_scope}")
    project_id = principal.get("project_id")
    return str(project_id) if project_id else None


def _dashboard_project_id(dashboard: object) -> str | None:
    project_id = getattr(dashboard, "project_id", None)
    return project_id or _session_project_id(getattr(dashboard, "session_id", None))


def _dashboard_list_scope(
    request: Request,
    project_id: str | None,
    session_id: str | None,
) -> tuple[str | None, str | None]:
    principal_project_id = _ensure_dashboard_scope(request, "dashboard:read")
    if principal_project_id is None:
        return project_id, session_id
    session_project_id = _session_project_id(session_id)
    if session_id and session_project_id is None:
        raise HTTPException(status_code=404, detail="dashboard not found")
    requested_project_id = project_id or session_project_id
    if requested_project_id and requested_project_id != principal_project_id:
        raise HTTPException(status_code=404, detail="dashboard not found")
    return (project_id or principal_project_id), session_id


def _dashboard_target_project_id(
    request: Request,
    project_id: str | None,
    session_id: str | None,
    required_scope: str,
) -> str | None:
    principal_project_id = _ensure_dashboard_scope(request, required_scope)
    if principal_project_id is None:
        return project_id
    session_project_id = _session_project_id(session_id)
    if session_id and session_project_id is None:
        raise HTTPException(status_code=404, detail="dashboard not found")
    requested_project_id = project_id or session_project_id
    if requested_project_id and requested_project_id != principal_project_id:
        raise HTTPException(status_code=404, detail="dashboard not found")
    return principal_project_id


def _ensure_dashboard_access(
    request: Request,
    dashboard: object,
    required_scope: str,
) -> None:
    principal_project_id = _ensure_dashboard_scope(request, required_scope)
    if principal_project_id is None:
        return
    dashboard_project_id = _dashboard_project_id(dashboard)
    if dashboard_project_id != principal_project_id:
        raise HTTPException(
            status_code=404,
            detail=f"dashboard not found: {getattr(dashboard, 'id', '')}",
        )
