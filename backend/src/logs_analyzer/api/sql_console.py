"""T-B-37 — Endpoint POST /sessions/{id}/sql (SQL console sandboxée)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from logs_analyzer import audit
from logs_analyzer.api._dependencies import validated_session_id
from logs_analyzer.api._openapi import responses_404_422
from logs_analyzer.api._rbac import require_role
from logs_analyzer.config import get_settings
from logs_analyzer.services.sql_sandbox import (
    SqlSandboxError,
    SqlSandboxTimeout,
    execute_sandboxed,
)

router = APIRouter(
    prefix="/sessions",
    tags=["sessions"],
    responses=responses_404_422,
)


class SqlQueryRequest(BaseModel):
    """Body de POST /sessions/{id}/sql."""

    query: str = Field(..., min_length=1, max_length=20_000)
    max_rows: int | None = Field(default=None, ge=1, le=100_000)


class SqlQueryResponse(BaseModel):
    """Réponse normalisée."""

    columns: list[str]
    rows: list[list[Any]]
    truncated: bool
    duration_ms: float


@router.post(
    "/{session_id}/sql",
    response_model=SqlQueryResponse,
    summary="T-B-37 — execute une SELECT read-only sandboxee sur la DuckDB session",
    description=(
        "Disponible si `sql_console_enabled=true` (off par defaut). "
        "Validation : SELECT only, fonctions read_csv/COPY/ATTACH/INSTALL/LOAD interdites, "
        "LIMIT auto-injecte (max 10k lignes default), timeout 30s."
    ),
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def execute_sql(
    payload: SqlQueryRequest,
    session_id: str = Depends(validated_session_id),
) -> SqlQueryResponse:
    settings = get_settings()
    if not settings.sql_console_enabled:
        raise HTTPException(
            status_code=403,
            detail="sql console disabled (set sql_console_enabled=true)",
        )
    cap = payload.max_rows or settings.sql_console_max_rows
    cap = min(cap, settings.sql_console_max_rows)
    try:
        res = execute_sandboxed(
            session_id,
            payload.query,
            max_rows=cap,
            timeout_s=settings.sql_console_timeout_s,
        )
    except SqlSandboxTimeout as exc:
        raise HTTPException(status_code=408, detail=str(exc)) from exc
    except SqlSandboxError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    audit.record(
        action="sql.execute",
        target_type="session",
        target_id=session_id,
        payload={
            "query_len": len(payload.query),
            "rows_returned": len(res.rows),
            "duration_ms": res.duration_ms,
        },
    )
    return SqlQueryResponse(
        columns=res.columns,
        rows=res.rows,
        truncated=res.truncated,
        duration_ms=res.duration_ms,
    )
