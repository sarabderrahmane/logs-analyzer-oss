"""T-B-57 — Router log sources distantes (S3 / GCS / Azure / SFTP / HTTP).

Endpoints :

- ``POST   /projects/{ref}/log-sources``         crée une source (config
  reçue en clair, chiffrée Fernet avant INSERT).
- ``GET    /projects/{ref}/log-sources``         liste les sources du
  projet (sans aucun secret).
- ``GET    /log-sources/{source_id}``            détail (sans secrets).
- ``PATCH  /log-sources/{source_id}``            toggle enabled / nom /
  default_session_id / config (la config patch écrase complètement
  l'ancienne — pas de merge partiel pour éviter de garder un access key
  obsolète à l'insu de l'opérateur).
- ``POST   /log-sources/{source_id}/trigger``    enqueue un
  ``ingest_remote_task`` immédiat (sans attendre le scheduler).
- ``DELETE /log-sources/{source_id}``            supprime la source.

Secrets : la config est acceptée en clair sur ``POST``/``PATCH``, mais
les réponses ne retournent **que** la liste des clés présentes (champ
``config_keys``). Pour reconstituer les secrets, il faut accès direct
au worker — ce qui est bien le seul rôle légitime.

Si ``log_sources_encryption_key`` n'est pas configurée côté settings,
les routes d'écriture renvoient 503 (refus explicite plutôt que stockage
en clair par défaut).
"""

from __future__ import annotations

from contextlib import suppress
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from logs_analyzer import audit
from logs_analyzer.api._openapi import responses_404_422
from logs_analyzer.api._rbac import require_role
from logs_analyzer.db.dialect import now_expr
from logs_analyzer.services import source_registry, tenancy
from logs_analyzer.services.secret_box import EncryptionUnavailableError
from logs_analyzer.services.source_registry import SUPPORTED_KINDS, LogSource
from logs_analyzer.sqlite_util import metadata_dialect

router = APIRouter(tags=["log-sources"], responses=responses_404_422)


class LogSourceCreate(BaseModel):
    kind: str = Field(..., description="s3 / gcs / az / sftp / http / cloudflare_logpush")
    name: str = Field(..., min_length=1, max_length=200)
    config: dict[str, Any] = Field(default_factory=dict)
    default_session_id: str | None = None
    enabled: bool = True


class LogSourcePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    config: dict[str, Any] | None = None
    default_session_id: str | None = None
    enabled: bool | None = None


class LogSourceRead(BaseModel):
    id: str
    project_id: str
    kind: str
    name: str
    enabled: bool
    default_session_id: str | None
    cursor: str | None
    last_run_at: str | None
    last_error: str | None
    created_at: str
    updated_at: str
    config_keys: list[str]


class LogSourceTriggered(BaseModel):
    source_id: str
    task_id: str | None
    """ID de la task Celery enqueue. None si Redis indisponible (la source
    reste enregistrée, retenter manuellement)."""


def _to_read(source: LogSource) -> LogSourceRead:
    return LogSourceRead(
        id=source.id,
        project_id=source.project_id,
        kind=source.kind,
        name=source.name,
        enabled=source.enabled,
        default_session_id=source.default_session_id,
        cursor=source.cursor,
        last_run_at=source.last_run_at,
        last_error=source.last_error,
        created_at=source.created_at,
        updated_at=source.updated_at,
        config_keys=list(source.config_keys),
    )


def _resolve_project(project_ref: str) -> tenancy.Project:
    p = tenancy.get_project(project_ref)
    if p is None:
        raise HTTPException(status_code=404, detail=f"project not found: {project_ref}")
    return p


def _ensure_source_in_project(source: LogSource, project_id: str) -> None:
    if source.project_id != project_id:
        # On masque l'existence cross-projet en répondant 404.
        raise HTTPException(status_code=404, detail=f"log source not found: {source.id}")


@router.post(
    "/projects/{project_ref}/log-sources",
    response_model=LogSourceRead,
    status_code=status.HTTP_201_CREATED,
    summary="T-B-57 — enregistre une source de logs distante",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def create_log_source(
    request: Request,
    project_ref: str,
    payload: LogSourceCreate,
) -> LogSourceRead:
    project = _resolve_project(project_ref)
    if payload.kind not in SUPPORTED_KINDS:
        raise HTTPException(status_code=422, detail=f"unsupported kind: {payload.kind}")
    try:
        source = source_registry.create_source(
            project_id=project.id,
            kind=payload.kind,
            name=payload.name,
            config=payload.config,
            default_session_id=payload.default_session_id,
            enabled=payload.enabled,
        )
    except EncryptionUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail="log_sources_encryption_key is not configured",
        ) from exc
    audit.record(
        action="log_source.create",
        target_type="log_source",
        target_id=source.id,
        payload={"project_id": project.id, "kind": payload.kind, "name": payload.name},
    )
    return _to_read(source)


@router.get(
    "/projects/{project_ref}/log-sources",
    response_model=list[LogSourceRead],
    summary="T-B-57 — liste les log sources d'un projet",
)
async def list_log_sources(request: Request, project_ref: str) -> list[LogSourceRead]:
    project = _resolve_project(project_ref)
    return [_to_read(s) for s in source_registry.list_for_project(project.id)]


@router.get(
    "/log-sources/{source_id}",
    response_model=LogSourceRead,
    summary="T-B-57 — détail d'une log source",
)
async def get_log_source(source_id: str) -> LogSourceRead:
    try:
        source = source_registry.get_source(source_id)
    except source_registry.LogSourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"log source not found: {source_id}") from exc
    return _to_read(source)


@router.patch(
    "/log-sources/{source_id}",
    response_model=LogSourceRead,
    summary="T-B-57 — modifie partiellement une log source",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def patch_log_source(source_id: str, payload: LogSourcePatch) -> LogSourceRead:
    try:
        existing = source_registry.get_source(source_id)
    except source_registry.LogSourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"log source not found: {source_id}") from exc

    # Pour les patchs sur ``config`` on délègue à
    # :func:`create_source` côté secret + on recopie les autres champs.
    # Sinon on met à jour les champs scalaires sans re-déchiffrer.
    if payload.config is not None:
        try:
            new_cipher_source = source_registry.create_source(
                project_id=existing.project_id,
                kind=existing.kind,
                name=payload.name or existing.name,
                config=payload.config,
                default_session_id=(
                    payload.default_session_id
                    if payload.default_session_id is not None
                    else existing.default_session_id
                ),
                enabled=payload.enabled if payload.enabled is not None else existing.enabled,
            )
        except EncryptionUnavailableError as exc:
            raise HTTPException(
                status_code=503,
                detail="log_sources_encryption_key is not configured",
            ) from exc
        # Supprime l'ancienne et garde la nouvelle (ID change : pratique
        # pour casser une rotation cursor + secret en même temps).
        source_registry.delete_source(existing.id)
        audit.record(
            action="log_source.patch",
            target_type="log_source",
            target_id=new_cipher_source.id,
            payload={"replaces": existing.id, "fields": ["config"]},
        )
        return _to_read(new_cipher_source)

    # Patch léger : enabled / name / default_session_id.
    if payload.enabled is not None:
        source_registry.set_enabled(source_id, payload.enabled)
    if payload.name is not None or payload.default_session_id is not None:
        # On passe par un update SQL direct via _conn pour éviter de
        # multiplier les helpers — la surface est petite.
        from logs_analyzer.services.source_registry import _conn

        with _conn() as c:
            updates: dict[str, Any] = {}
            if payload.name is not None:
                updates["name"] = payload.name
            if payload.default_session_id is not None:
                updates["default_session_id"] = payload.default_session_id
            if updates:
                cols = ", ".join(f"{k} = ?" for k in updates)
                c.execute(
                    f"UPDATE log_sources SET {cols}, updated_at = {now_expr(metadata_dialect())} "  # noqa: S608
                    f"WHERE id = ?",
                    (*updates.values(), source_id),
                )
    audit.record(
        action="log_source.patch",
        target_type="log_source",
        target_id=source_id,
        payload=payload.model_dump(exclude={"config"}, exclude_unset=True),
    )
    return _to_read(source_registry.get_source(source_id))


@router.post(
    "/log-sources/{source_id}/trigger",
    response_model=LogSourceTriggered,
    summary="T-B-57 — enqueue un pull immédiat (hors scheduler)",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def trigger_log_source(source_id: str) -> LogSourceTriggered:
    try:
        source_registry.get_source(source_id)
    except source_registry.LogSourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"log source not found: {source_id}") from exc
    from logs_analyzer.tasks.ingest_remote_task import ingest_remote_task

    task_id: str | None = None
    with suppress(Exception):
        async_result = ingest_remote_task.delay(source_id)
        task_id = async_result.id
    audit.record(
        action="log_source.trigger",
        target_type="log_source",
        target_id=source_id,
        payload={"task_id": task_id},
    )
    return LogSourceTriggered(source_id=source_id, task_id=task_id)


@router.delete(
    "/log-sources/{source_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="T-B-57 — supprime une log source",
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def delete_log_source(source_id: str) -> None:
    if not source_registry.delete_source(source_id):
        raise HTTPException(status_code=404, detail=f"log source not found: {source_id}")
    audit.record(
        action="log_source.delete",
        target_type="log_source",
        target_id=source_id,
        payload={},
    )
