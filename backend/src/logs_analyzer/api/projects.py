"""T-B-49 — Router projets multi-tenant.

Expose :
- ``POST /projects`` — création d'un projet
- ``GET /projects`` — liste paginée
- ``GET /projects/{ref}`` — détail (slug ou UUID)
- ``PATCH /projects/{ref}`` — mise à jour partielle
- ``DELETE /projects/{ref}`` — supprime (refuse pour ``default``)
- ``GET /projects/{ref}/sessions`` — sessions du projet
- ``POST /projects/{ref}/sessions`` — crée une session attachée
- ``POST /projects/{ref}/api-keys`` — provisionne une nouvelle clé
- ``GET  /projects/{ref}/api-keys`` — liste les clés actives (sans secret)
- ``DELETE /api-keys/{api_key_id}`` — révoque une clé
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status

from logs_analyzer import audit, metadata
from logs_analyzer.api._dependencies import principal_has_scope
from logs_analyzer.api._openapi import responses_404_409_422
from logs_analyzer.api._pagination import (
    PaginationParams,
    pagination,
)
from logs_analyzer.api._rbac import require_global_admin, require_role, require_scope
from logs_analyzer.middleware.auth import request_principal
from logs_analyzer.schemas import (
    ApiKeyCreate,
    ApiKeyCreated,
    ApiKeyDeleted,
    ApiKeyRead,
    MembershipCreate,
    MembershipDeleted,
    MembershipRead,
    Page,
    ProjectCreate,
    ProjectDeleted,
    ProjectPatch,
    ProjectRead,
    SessionCreate,
    SessionRead,
)
from logs_analyzer.services import tenancy

router = APIRouter(
    prefix="/projects",
    tags=["projects"],
    responses=responses_404_409_422,
)


@router.post(
    "",
    response_model=ProjectRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crée un projet (multi-tenancy T-B-49).",
    # Seules les cles statiques/admin globales creent de nouveaux projets.
    # Les cles DB sont deja scopees a un projet existant.
    dependencies=[Depends(require_global_admin)],
)
async def create_project(request: Request, payload: ProjectCreate) -> ProjectRead:
    p = tenancy.create_project(name=payload.name, slug=payload.slug)
    audit.record(
        action="project.create",
        target_type="project",
        target_id=p.id,
        payload={"slug": p.slug, "name": p.name},
    )
    return ProjectRead(**tenancy.project_to_dict(p))


@router.get(
    "",
    response_model=Page[ProjectRead],
    summary="Liste les projets (paginés, tri par défaut created_at:desc).",
)
async def list_projects(
    request: Request,
    page_params: PaginationParams = Depends(pagination),
) -> Page[ProjectRead]:
    principal = request_principal(request)
    if principal and principal.get("kind") == "project_api_key":
        if not principal_has_scope(principal, "project:read"):
            raise HTTPException(status_code=403, detail="missing scope: project:read")
        p = tenancy.get_project(str(principal.get("project_id") or ""))
        items = (
            [ProjectRead(**tenancy.project_to_dict(p))]
            if p and page_params.offset == 0 and page_params.limit > 0
            else []
        )
        total = len(items)
    elif principal and principal.get("kind") == "jwt" and principal.get("project_ids") is not None:
        # Phase 4.3 étape 1 — JWT membre : ne liste que ses projets.
        member_ids = set(principal["project_ids"])
        mine = [p for p in tenancy.list_projects(limit=1000, offset=0) if p.id in member_ids]
        page_slice = mine[page_params.offset : page_params.offset + page_params.limit]
        items = [ProjectRead(**tenancy.project_to_dict(p)) for p in page_slice]
        total = len(mine)
    else:
        items = [
            ProjectRead(**tenancy.project_to_dict(p))
            for p in tenancy.list_projects(
                limit=page_params.limit,
                offset=page_params.offset,
            )
        ]
        total = tenancy.count_projects()
    return Page[ProjectRead].build(
        items=items,
        total=total,
        page=page_params.page,
        per_page=page_params.per_page,
    )


@router.get(
    "/{project_ref}",
    response_model=ProjectRead,
    summary="Détail d'un projet (par UUID ou slug).",
)
async def get_project(request: Request, project_ref: str) -> ProjectRead:
    p = tenancy.get_project(project_ref)
    if p is None:
        raise HTTPException(status_code=404, detail=f"project not found: {project_ref}")
    _ensure_project_access(request, p, "project:read")
    return ProjectRead(**tenancy.project_to_dict(p))


@router.patch(
    "/{project_ref}",
    response_model=ProjectRead,
    summary="Met à jour partiellement un projet.",
    dependencies=[Depends(require_scope("project:write"))],
)
async def patch_project(request: Request, payload: ProjectPatch, project_ref: str) -> ProjectRead:
    existing = tenancy.get_project(project_ref)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"project not found: {project_ref}")
    _ensure_project_access(request, existing, "project:write")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return ProjectRead(**tenancy.project_to_dict(existing))
    refreshed = tenancy.update_project(project_ref, **updates)
    assert refreshed is not None
    audit.record(
        action="project.patch",
        target_type="project",
        target_id=refreshed.id,
        payload=updates,
    )
    return ProjectRead(**tenancy.project_to_dict(refreshed))


@router.delete(
    "/{project_ref}",
    response_model=ProjectDeleted,
    summary="Supprime un projet (les sessions deviennent orphelines).",
    dependencies=[Depends(require_scope("project:write"))],
)
async def delete_project(request: Request, project_ref: str) -> ProjectDeleted:
    existing = tenancy.get_project(project_ref)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"project not found: {project_ref}")
    _ensure_project_access(request, existing, "project:write")
    try:
        tenancy.delete_project(project_ref)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    audit.record(
        action="project.delete",
        target_type="project",
        target_id=existing.id,
        payload={"slug": existing.slug},
    )
    return ProjectDeleted(project_id=existing.id)


# ---------------------------------------------------------------------------
# Sessions scopées
# ---------------------------------------------------------------------------


@router.get(
    "/{project_ref}/sessions",
    response_model=Page[SessionRead],
    summary="Liste les sessions du projet.",
)
async def list_project_sessions(
    request: Request,
    project_ref: str,
    page_params: PaginationParams = Depends(pagination),
) -> Page[SessionRead]:
    p = tenancy.get_project(project_ref)
    if p is None:
        raise HTTPException(status_code=404, detail=f"project not found: {project_ref}")
    _ensure_project_access(request, p, "session:read")
    rows = tenancy.list_sessions_for_project(
        p.id,
        limit=page_params.limit,
        offset=page_params.offset,
    )
    items: list[SessionRead] = []
    for r in rows:
        # Filtrer les colonnes propres à SessionRead (project_id ignoré côté
        # schéma).
        clean = {
            k: v
            for k, v in r.items()
            if k
            in {
                "id",
                "label",
                "site_url",
                "status",
                "created_at",
                "updated_at",
                "file_name",
                "window_start",
                "window_end",
                "total_hits",
                "googlebot_hits",
                "ai_bot_hits",
                "spoofed_hits",
                "error",
            }
        }
        items.append(SessionRead(**clean))
    total = tenancy.count_sessions_for_project(p.id)
    return Page[SessionRead].build(
        items=items,
        total=total,
        page=page_params.page,
        per_page=page_params.per_page,
    )


@router.post(
    "/{project_ref}/sessions",
    response_model=SessionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crée une session attachée au projet.",
    dependencies=[Depends(require_scope("session:write"))],
)
async def create_project_session(
    request: Request,
    payload: SessionCreate,
    project_ref: str,
) -> SessionRead:
    p = tenancy.get_project(project_ref)
    if p is None:
        raise HTTPException(status_code=404, detail=f"project not found: {project_ref}")
    _ensure_project_access(request, p, "session:write")
    s = metadata.create_session(label=payload.label, site_url=payload.site_url, project_id=p.id)
    audit.record(
        action="session.create",
        target_type="session",
        target_id=s.id,
        payload={"label": payload.label, "site_url": payload.site_url, "project_id": p.id},
    )
    return SessionRead(**metadata.session_to_dict(s))


# ---------------------------------------------------------------------------
# API keys (T-B-50 partial : provisioning des clés au scope projet)
# ---------------------------------------------------------------------------


@router.post(
    "/{project_ref}/api-keys",
    response_model=ApiKeyCreated,
    status_code=status.HTTP_201_CREATED,
    summary="Provisionne une API key scopée au projet (T-B-50). raw_key non rejouable.",
    dependencies=[Depends(require_scope("api_key:write"))],
)
async def create_api_key(
    request: Request,
    project_ref: str,
    payload: ApiKeyCreate,
) -> ApiKeyCreated:
    p = tenancy.get_project(project_ref)
    if p is None:
        raise HTTPException(status_code=404, detail=f"project not found: {project_ref}")
    _ensure_project_access(request, p, "api_key:write")
    rec, raw = tenancy.create_api_key(
        project_id=p.id,
        scopes=payload.scopes,
        expires_at=payload.expires_at,
    )
    audit.record(
        action="api_key.create",
        target_type="api_key",
        target_id=rec.id,
        payload={"project_id": p.id, "scopes": payload.scopes},
    )
    return ApiKeyCreated(**tenancy.api_key_to_dict(rec), raw_key=raw)


@router.get(
    "/{project_ref}/api-keys",
    response_model=list[ApiKeyRead],
    summary="Liste les API keys du projet (sans la valeur brute).",
)
async def list_project_api_keys(request: Request, project_ref: str) -> list[ApiKeyRead]:
    p = tenancy.get_project(project_ref)
    if p is None:
        raise HTTPException(status_code=404, detail=f"project not found: {project_ref}")
    _ensure_project_access(request, p, "api_key:read")
    return [ApiKeyRead(**tenancy.api_key_to_dict(k)) for k in tenancy.list_api_keys(p.id)]


# ---------------------------------------------------------------------------
# Phase 4.3 étape 1 — memberships (admin-only : gouvernance des accès)
# ---------------------------------------------------------------------------


@router.post(
    "/{project_ref}/members",
    response_model=MembershipRead,
    status_code=status.HTTP_201_CREATED,
    summary="Phase 4.3 — ajoute (ou met à jour) un membre JWT du projet.",
    dependencies=[Depends(require_role("admin"))],
)
async def add_project_member(project_ref: str, payload: MembershipCreate) -> MembershipRead:
    try:
        m = tenancy.upsert_membership(
            user_email=payload.email,
            project_ref=project_ref,
            role=payload.role,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit.record(
        action="membership.upsert",
        target_type="project_membership",
        target_id=m.id,
        payload={"project_id": m.project_id, "user_email": m.user_email, "role": m.role},
    )
    return MembershipRead(**tenancy.membership_to_dict(m))


@router.get(
    "/{project_ref}/members",
    response_model=list[MembershipRead],
    summary="Phase 4.3 — liste les membres JWT du projet.",
    dependencies=[Depends(require_role("admin"))],
)
async def list_project_members(project_ref: str) -> list[MembershipRead]:
    if tenancy.get_project(project_ref) is None:
        raise HTTPException(status_code=404, detail=f"project not found: {project_ref}")
    return [
        MembershipRead(**tenancy.membership_to_dict(m))
        for m in tenancy.list_memberships(project_ref=project_ref)
    ]


@router.delete(
    "/{project_ref}/members/{user_email}",
    response_model=MembershipDeleted,
    summary="Phase 4.3 — retire un membre du projet.",
    dependencies=[Depends(require_role("admin"))],
)
async def remove_project_member(project_ref: str, user_email: str) -> MembershipDeleted:
    p = tenancy.get_project(project_ref)
    if p is None:
        raise HTTPException(status_code=404, detail=f"project not found: {project_ref}")
    if not tenancy.remove_membership(user_email=user_email, project_ref=project_ref):
        raise HTTPException(
            status_code=404,
            detail=f"membership not found: {user_email} in {project_ref}",
        )
    audit.record(
        action="membership.delete",
        target_type="project_membership",
        target_id=f"{user_email}:{p.id}",
        payload={"project_id": p.id, "user_email": user_email},
    )
    return MembershipDeleted(user_email=user_email.strip().lower(), project_id=p.id)


# ---------------------------------------------------------------------------
# Endpoint global pour révoquer (en dehors du scope projet/{ref})
# ---------------------------------------------------------------------------

api_keys_router = APIRouter(
    prefix="/api-keys",
    tags=["projects"],
    responses=responses_404_409_422,
)


@api_keys_router.delete(
    "/{api_key_id}",
    response_model=ApiKeyDeleted,
    summary="Révoque une API key.",
    dependencies=[Depends(require_scope("api_key:write"))],
)
async def delete_api_key(request: Request, api_key_id: str) -> ApiKeyDeleted:
    existing = tenancy.get_api_key(api_key_id)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"api_key not found: {api_key_id}")
    _ensure_api_key_access(request, existing, "api_key:write")
    ok = tenancy.delete_api_key(api_key_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"api_key not found: {api_key_id}")
    audit.record(
        action="api_key.delete",
        target_type="api_key",
        target_id=api_key_id,
        payload={},
    )
    return ApiKeyDeleted(api_key_id=api_key_id)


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
    if principal.get("kind") == "jwt":
        # Phase 4.3 étape 1 — JWT membre : accès limité à ses projets.
        # ``project_ids`` None = pas de membership → cross-tenant historique.
        member_projects = principal.get("project_ids")
        if member_projects is not None and project.id not in member_projects:
            raise HTTPException(status_code=404, detail=f"project not found: {project.slug}")
        return
    if principal.get("project_id") != project.id:
        raise HTTPException(status_code=404, detail=f"project not found: {project.slug}")


# Phase 4.1 — l'ancien helper _ensure_global_admin est devenu la dépendance
# déclarative ``_rbac.require_global_admin`` (posée sur POST /projects).


def _ensure_api_key_access(
    request: Request,
    key: tenancy.ApiKeyRecord,
    required_scope: str,
) -> None:
    principal = request_principal(request)
    if principal is None or principal.get("kind") == "static_api_key":
        return
    if not principal_has_scope(principal, required_scope):
        raise HTTPException(status_code=403, detail=f"missing scope: {required_scope}")
    if principal.get("project_id") != key.project_id:
        raise HTTPException(status_code=404, detail=f"api_key not found: {key.id}")
