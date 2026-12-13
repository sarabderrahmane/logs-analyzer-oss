"""Phase 5.3 — Upload résumable par chunks (audit UX, priorité haute).

L'upload historique (``POST /sessions/{id}/upload``) envoie jusqu'à
2 Go en une requête : une rupture réseau redémarre tout. Ce module
implémente un protocole offset-based minimal (équivalent tus réduit à
notre besoin) :

- ``POST   /sessions/{id}/uploads``                → intent (nom, taille,
  paramètres d'ingestion figés), fichier ``.part`` en staging ;
- ``PUT    /sessions/{id}/uploads/{uid}?offset=N`` → append d'un chunk
  brut ; 409 + offset courant si le client est désynchronisé (base de
  la reprise) ;
- ``GET    /sessions/{id}/uploads/{uid}``          → sonde de reprise ;
- ``POST   /sessions/{id}/uploads/{uid}/complete`` → quota réservé,
  ``.part`` promu en staging définitif, job Celery identique au flux
  historique ;
- ``DELETE /sessions/{id}/uploads/{uid}``          → annulation propre :
  rien n'a été dispatché, la session reste intacte.

L'état vit dans la table SQLite ``resumable_uploads`` (migration meta
0020). Les uploads abandonnés (> ``_STALE_AFTER_H`` sans écriture) sont
purgés opportunistement à chaque création.
"""

from __future__ import annotations

import asyncio
import secrets
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from logs_analyzer import audit, jobs, metadata
from logs_analyzer.api._dependencies import validated_session_id
from logs_analyzer.api._openapi import responses_404_422
from logs_analyzer.api._rbac import require_role
from logs_analyzer.config import get_settings, upload_staging_dir
from logs_analyzer.schemas.jobs import UploadAccepted
from logs_analyzer.sqlite_util import connect_metadata
from logs_analyzer.tasks.ingest_task import ingest_task

log = structlog.get_logger()

router = APIRouter(
    prefix="/sessions",
    tags=["sessions"],
    responses=responses_404_422,
)

_STALE_AFTER_H = 24


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class ResumableUploadCreate(BaseModel):
    """POST /sessions/{id}/uploads body."""

    file_name: str = Field(..., min_length=1, max_length=512)
    size_bytes: int = Field(..., gt=0)
    mode: Literal["replace", "append", "dedup"] = "append"
    timezone: str | None = Field(default=None, max_length=64)
    response_time_unit: Literal["auto", "s", "ms", "us"] | None = None


class ResumableUploadState(BaseModel):
    """État d'un upload résumable (création + sonde de reprise)."""

    upload_id: str
    session_id: str
    file_name: str
    size_bytes: int
    received_bytes: int
    status: str
    # Taille de chunk recommandée au client (purement indicative : le
    # serveur accepte n'importe quelle taille, seul l'offset fait foi).
    chunk_size: int = 8 * 1024 * 1024


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def _conn() -> Iterator[sqlite3.Connection]:
    conn = connect_metadata()
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _get_upload(conn: sqlite3.Connection, session_id: str, upload_id: str) -> sqlite3.Row:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM resumable_uploads WHERE id = ? AND session_id = ?",
        (upload_id, session_id),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"upload not found: {upload_id}")
    return row


def _purge_stale_uploads(conn: sqlite3.Connection) -> None:
    """Purge opportuniste des uploads abandonnés (fichier + row)."""
    cutoff = (datetime.now(UTC) - timedelta(hours=_STALE_AFTER_H)).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = conn.execute(
        "SELECT id, staging_path FROM resumable_uploads"
        " WHERE status = 'pending' AND updated_at < ?",
        (cutoff,),
    ).fetchall()
    for row in rows:
        Path(row["staging_path"]).unlink(missing_ok=True)
        conn.execute("DELETE FROM resumable_uploads WHERE id = ?", (row["id"],))
    if rows:
        log.info("resumable_upload.purged_stale", count=len(rows))


def _state(row: sqlite3.Row) -> ResumableUploadState:
    return ResumableUploadState(
        upload_id=row["id"],
        session_id=row["session_id"],
        file_name=row["file_name"],
        size_bytes=row["size_bytes"],
        received_bytes=row["received_bytes"],
        status=row["status"],
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.post(
    "/{session_id}/uploads",
    response_model=ResumableUploadState,
    status_code=201,
    dependencies=[Depends(require_role("editor", "admin"))],
    summary="Phase 5.3 — crée un upload résumable (intent + fichier .part).",
)
def create_resumable_upload(
    body: ResumableUploadCreate,
    session_id: str = Depends(validated_session_id),
) -> ResumableUploadState:
    # Endpoint sync (threadpool FastAPI) : les I/O disque (touch) et
    # SQLite sont bloquantes par nature.
    settings = get_settings()
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")

    suffix = Path(body.file_name).suffix
    # Import tardif : évite un cycle si sessions.py importe ce module un jour.
    from logs_analyzer.api.sessions import DENIED_UPLOAD_EXTS

    if suffix.lower() in DENIED_UPLOAD_EXTS:
        raise HTTPException(
            status_code=415,
            detail=(
                f"Le format {suffix!r} n'est pas supporte. "
                "Uploadez des logs bruts (Apache/Nginx/JSON-lines), "
                "compresses .gz, ou une archive .zip/.rar."
            ),
        )
    if body.size_bytes > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"upload > {settings.max_upload_bytes // (1024 * 1024)} MB",
        )
    if body.timezone is not None:
        from logs_analyzer.parsers import resolve_timezone

        try:
            resolve_timezone(body.timezone)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    upload_id = secrets.token_urlsafe(16)
    staging = upload_staging_dir()
    part_path = staging / f"{session_id}_{upload_id}.part"
    part_path.touch()

    now = _now()
    with _conn() as conn:
        _purge_stale_uploads(conn)
        conn.execute(
            """
            INSERT INTO resumable_uploads
                (id, session_id, file_name, size_bytes, received_bytes,
                 status, mode, timezone, response_time_unit, staging_path,
                 created_at, updated_at)
            VALUES (?, ?, ?, ?, 0, 'pending', ?, ?, ?, ?, ?, ?)
            """,
            (
                upload_id,
                session_id,
                body.file_name,
                body.size_bytes,
                body.mode,
                body.timezone,
                body.response_time_unit,
                str(part_path),
                now,
                now,
            ),
        )
        row = _get_upload(conn, session_id, upload_id)
    return _state(row)


@router.put(
    "/{session_id}/uploads/{upload_id}",
    response_model=ResumableUploadState,
    dependencies=[Depends(require_role("editor", "admin"))],
    summary=(
        "Phase 5.3 — append un chunk brut à l'offset donné. 409 avec "
        "l'offset courant si le client est désynchronisé (reprise)."
    ),
)
async def append_chunk(
    upload_id: str,
    request: Request,
    offset: int = Query(..., ge=0),
    session_id: str = Depends(validated_session_id),
) -> ResumableUploadState:
    settings = get_settings()
    with _conn() as conn:
        row = _get_upload(conn, session_id, upload_id)
    if row["status"] != "pending":
        raise HTTPException(status_code=409, detail=f"upload is {row['status']}, not pending")
    if offset != row["received_bytes"]:
        # Le client rejoue un chunk déjà reçu ou a sauté un trou : il doit
        # reprendre à l'offset serveur. 409 + état courant.
        raise HTTPException(
            status_code=409,
            detail=f"offset mismatch: server at {row['received_bytes']}, got {offset}",
        )

    part_path = Path(row["staging_path"])
    size_limit = min(int(row["size_bytes"]), settings.max_upload_bytes)
    written = 0
    try:
        # Écriture bloquante assumée (chunks ≤ ~8 Mo sur disque local),
        # même compromis que upload_logs (sessions.py) — l'endpoint doit
        # rester async pour consommer request.stream().
        with part_path.open("ab") as out:  # noqa: ASYNC230
            # Garde anti-course : si un autre writer a avancé le fichier
            # entre le SELECT et l'open, l'offset disque fait foi.
            if out.tell() != offset:
                raise HTTPException(
                    status_code=409,
                    detail=f"offset mismatch: server at {out.tell()}, got {offset}",
                )
            async for chunk in request.stream():
                if not chunk:
                    continue
                written += len(chunk)
                if offset + written > size_limit:
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            f"chunk exceeds declared size_bytes ({offset + written} > {size_limit})"
                        ),
                    )
                out.write(chunk)
    except HTTPException:
        # Chunk partiellement écrit : on tronque au dernier offset cohérent
        # pour que la reprise reparte d'un état connu.
        with part_path.open("ab") as out:  # noqa: ASYNC230
            out.truncate(offset)
        raise
    except OSError as exc:
        with suppress(OSError), part_path.open("ab") as out:  # noqa: ASYNC230
            out.truncate(offset)
        raise HTTPException(status_code=500, detail=f"cannot write chunk: {exc}") from exc

    now = _now()
    with _conn() as conn:
        conn.execute(
            "UPDATE resumable_uploads SET received_bytes = ?, updated_at = ? WHERE id = ?",
            (offset + written, now, upload_id),
        )
        row = _get_upload(conn, session_id, upload_id)
    return _state(row)


@router.get(
    "/{session_id}/uploads/{upload_id}",
    response_model=ResumableUploadState,
    summary="Phase 5.3 — sonde de reprise : offset reçu et statut.",
)
async def get_resumable_upload(
    upload_id: str,
    session_id: str = Depends(validated_session_id),
) -> ResumableUploadState:
    with _conn() as conn:
        row = _get_upload(conn, session_id, upload_id)
    return _state(row)


@router.post(
    "/{session_id}/uploads/{upload_id}/complete",
    response_model=UploadAccepted,
    status_code=202,
    dependencies=[Depends(require_role("editor", "admin"))],
    summary=(
        "Phase 5.3 — finalise l'upload : quota réservé, .part promu en "
        "staging définitif, job d'ingestion dispatché (identique au flux "
        "mono-requête)."
    ),
)
async def complete_resumable_upload(
    upload_id: str,
    session_id: str = Depends(validated_session_id),
) -> UploadAccepted:
    settings = get_settings()
    s = metadata.get_session(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session not found: {session_id}")

    with _conn() as conn:
        row = _get_upload(conn, session_id, upload_id)
    if row["status"] != "pending":
        raise HTTPException(status_code=409, detail=f"upload is {row['status']}, not pending")
    if row["received_bytes"] != row["size_bytes"]:
        raise HTTPException(
            status_code=409,
            detail=(
                f"upload incomplete: {row['received_bytes']}/{row['size_bytes']} bytes received"
            ),
        )

    # I/O métadonnées ponctuelles (exists/rename) sur disque local : le
    # coût est négligeable, l'endpoint reste async pour create_task.
    part_path = Path(row["staging_path"])
    if not part_path.exists():  # noqa: ASYNC240
        raise HTTPException(status_code=410, detail="staging file vanished (purged?)")

    # Quota réservé à la finalisation seulement : un upload abandonné ne
    # bloque jamais le quota de la session/du projet.
    try:
        session_uploaded_bytes, project_uploaded_bytes = metadata.reserve_session_upload_bytes(
            session_id,
            int(row["size_bytes"]),
            max_session_upload_bytes=settings.max_session_upload_bytes,
            max_project_upload_bytes=settings.max_project_upload_bytes,
        )
    except metadata.UploadQuotaExceeded as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc

    file_name = row["file_name"]
    suffix = Path(file_name).suffix
    staged_path = part_path.parent / f"{session_id}_{uuid.uuid4()}{suffix}"
    part_path.rename(staged_path)  # noqa: ASYNC240

    job = jobs.create_job(
        session_id=session_id,
        kind="ingest",
        file_name=file_name,
        file_path=str(staged_path),
    )
    metadata.update_session(session_id, status="processing", file_name=file_name)
    # Même contrat que l'upload mono-requête : toujours 202 + job_id, les
    # erreurs d'ingest vivent dans la table jobs (poll côté client).
    with suppress(Exception):
        ingest_task.delay(
            job.id,
            mode=row["mode"],
            timezone_override=row["timezone"],
            response_time_unit=row["response_time_unit"],
        )

    # Auto-trigger CrawlObserver au 1er upload (même règle que le flux
    # historique) — fire-and-forget.
    if s.crawlobserver_session_id is None and s.crawlobserver_status != "triggered":
        from logs_analyzer.api.sessions import _BACKGROUND_TASKS, _safe_auto_crawl

        with suppress(RuntimeError):
            task = asyncio.create_task(_safe_auto_crawl(session_id))
            _BACKGROUND_TASKS.add(task)
            task.add_done_callback(_BACKGROUND_TASKS.discard)

    now = _now()
    with _conn() as conn:
        conn.execute(
            "UPDATE resumable_uploads SET status = 'completed', updated_at = ? WHERE id = ?",
            (now, upload_id),
        )

    audit.record(
        action="session.upload",
        target_type="session",
        target_id=session_id,
        payload={
            "file_name": file_name,
            "size_bytes": int(row["size_bytes"]),
            "session_uploaded_bytes": session_uploaded_bytes,
            "project_uploaded_bytes": project_uploaded_bytes,
            "job_id": job.id,
            "resumable": True,
        },
    )

    return UploadAccepted(
        job_id=job.id,
        session_id=session_id,
        file_name=file_name,
        size_bytes=int(row["size_bytes"]),
        poll_url=f"/api/jobs/{job.id}",
        stream_url=f"/api/jobs/{job.id}/stream",
    )


@router.delete(
    "/{session_id}/uploads/{upload_id}",
    status_code=204,
    dependencies=[Depends(require_role("editor", "admin"))],
    summary=(
        "Phase 5.3 — annule un upload résumable : .part supprimé, aucun "
        "job dispatché, la session reste intacte."
    ),
)
def cancel_resumable_upload(
    upload_id: str,
    session_id: str = Depends(validated_session_id),
) -> None:
    # Endpoint sync (threadpool) : unlink + SQLite bloquants par nature.
    with _conn() as conn:
        row = _get_upload(conn, session_id, upload_id)
        if row["status"] == "completed":
            raise HTTPException(status_code=409, detail="upload already completed, cannot cancel")
        Path(row["staging_path"]).unlink(missing_ok=True)
        conn.execute(
            "UPDATE resumable_uploads SET status = 'cancelled', updated_at = ? WHERE id = ?",
            (_now(), upload_id),
        )
    audit.record(
        action="session.upload_cancelled",
        target_type="session",
        target_id=session_id,
        payload={"upload_id": upload_id, "file_name": row["file_name"]},
    )
