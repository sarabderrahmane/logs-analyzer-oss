"""Phase 5.2 étape 1 — preview d'ingestion (socle backend du wizard).

L'audit UX relève qu'aucune validation n'existe avant de lancer une
ingestion : pas de prévisualisation des lignes, pas de choix explicite du
fuseau ou du format de temps, pas de score qualité. Cet endpoint analyse
les premières lignes d'un fichier SANS l'ingérer :

- format détecté (apache_combined / json_lines / unknown) ;
- échantillon de hits parsés (10) pour vérification visuelle ;
- taux d'erreur de parsing sur l'échantillon ;
- télémétrie timezone : offsets vus dans les lignes vs lignes naïves
  (auxquelles ``DEFAULT_LOG_TIMEZONE`` sera appliqué) ;
- unité du champ temps de réponse détectée (``us`` entier Apache %D,
  ``s`` décimal Nginx $request_time, ``mixed``, ``none``) ;
- fenêtre temporelle estimée de l'échantillon.

Le fichier est lu au plus ``_MAX_PREVIEW_BYTES`` / ``_MAX_PREVIEW_LINES``
— une preview, pas une ingestion. gzip supporté (garde anti-bombe de
``_open_log_file`` incluse).
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import structlog
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from logs_analyzer.api._openapi import responses_404_422
from logs_analyzer.api._rbac import require_role
from logs_analyzer.config import get_settings
from logs_analyzer.parsers import detect_format, parse_log_line
from logs_analyzer.parsers.apache_combined import _APACHE_TS_RE, _LINE_RE
from logs_analyzer.parsers.dispatcher import (
    GzipBombError,
    LogFormat,
    _open_log_file,
    _resolve_default_tz,
)

log = structlog.get_logger()

router = APIRouter(prefix="/ingest", tags=["sessions"], responses=responses_404_422)

_MAX_PREVIEW_BYTES = 2 * 1024 * 1024  # 2 Mo lus au maximum
_MAX_PREVIEW_LINES = 500
_SAMPLE_SIZE = 10


class PreviewHit(BaseModel):
    ts: str
    method: str
    url_path: str
    url_query: str = ""
    status: int
    response_time_ms: int = 0
    client_ip: str = ""
    user_agent: str = ""
    host: str | None = None


class IngestPreviewResponse(BaseModel):
    file_name: str
    format: str = Field(description="apache_combined | json_lines | unknown")
    lines_read: int
    parsed: int
    parse_errors: int
    error_rate: float = Field(description="Erreurs / lignes non vides lues (0-1).")
    truncated: bool = Field(description="True si le fichier dépasse la fenêtre de preview.")
    sample: list[PreviewHit] = Field(default_factory=list)
    window_start: str | None = None
    window_end: str | None = None
    timezone_offsets_seen: list[str] = Field(
        default_factory=list,
        description="Offsets rencontrés dans les lignes Apache (ex. +0200).",
    )
    timezone_naive_lines: int = Field(
        default=0,
        description="Lignes Apache sans offset — DEFAULT_LOG_TIMEZONE s'appliquera.",
    )
    timezone_assumed: str = Field(description="Valeur courante de DEFAULT_LOG_TIMEZONE.")
    response_time_unit_detected: str = Field(
        description="us (entier Apache %D) | s (décimal Nginx) | mixed | none."
    )
    response_time_values: int = 0


@dataclass
class _ApacheStats:
    """Télémétrie timezone + unité TTFB collectée sur les lignes Apache."""

    offsets: set[str] = field(default_factory=set)
    naive: int = 0
    rt_values: int = 0
    rt_units: set[str] = field(default_factory=set)


def _analyze_apache_line(line: str, stats: _ApacheStats) -> None:
    """Alimente les compteurs timezone + unité TTFB depuis une ligne Apache."""
    m = _LINE_RE.match(line)
    if not m:
        return
    ts_match = _APACHE_TS_RE.match(f"[{m.group('time')}]")
    if ts_match:
        raw_tz = ts_match.group(7)
        if raw_tz:
            stats.offsets.add(raw_tz)
        else:
            stats.naive += 1
    rest = (m.groupdict().get("rest") or "").split()
    if rest:
        token = rest[0]
        try:
            float(token)
        except ValueError:
            return
        stats.rt_values += 1
        stats.rt_units.add("s" if ("." in token or "e" in token.lower()) else "us")


@router.post(
    "/preview",
    response_model=IngestPreviewResponse,
    summary=(
        "Phase 5.2 — analyse les premières lignes d'un fichier de logs sans "
        "l'ingérer : format, échantillon, qualité, timezone, unité TTFB."
    ),
    dependencies=[Depends(require_role("editor", "admin"))],
)
async def ingest_preview(file: UploadFile = File(...)) -> IngestPreviewResponse:
    raw = await file.read(_MAX_PREVIEW_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=422, detail="empty file")
    truncated_bytes = len(raw) > _MAX_PREVIEW_BYTES
    if truncated_bytes:
        raw = raw[:_MAX_PREVIEW_BYTES]

    # Passe par un fichier temporaire pour réutiliser _open_log_file
    # (décodage + gzip + garde anti-bombe) à l'identique de l'ingestion.
    suffix = Path(file.filename or "preview.log").suffix or ".log"
    fd, tmp_path = tempfile.mkstemp(prefix="ingest_preview_", suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)

        lines: list[str] = []
        try:
            with _open_log_file(Path(tmp_path)) as fh:
                for raw_line in fh:
                    s = raw_line.strip()
                    if not s or s.startswith("#"):
                        continue
                    lines.append(s)
                    if len(lines) >= _MAX_PREVIEW_LINES:
                        break
        except GzipBombError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except EOFError as exc:
            # gzip tronqué (client qui n'envoie que le début du fichier).
            # Sur les petits fichiers tout tient dans le premier read
            # bufferisé → rien de récupérable : message actionnable.
            if not lines:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        "gzip tronqué — envoyer le fichier .gz complet "
                        "pour la preview (ou un extrait non compressé)."
                    ),
                ) from exc
        except OSError as exc:
            raise HTTPException(status_code=422, detail=f"unreadable file: {exc}") from exc
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            log.warning("ingest_preview.tmp_cleanup_failed", path=tmp_path)

    if not lines:
        raise HTTPException(status_code=422, detail="no parseable lines found")

    fmt = detect_format(lines[:50])
    settings = get_settings()
    tz = _resolve_default_tz()

    stats = _ApacheStats()
    sample: list[PreviewHit] = []
    parsed = 0
    errors = 0
    window_start = None
    window_end = None

    for line in lines:
        if fmt == LogFormat.UNKNOWN:
            break
        if fmt == LogFormat.APACHE_COMBINED:
            _analyze_apache_line(line, stats)
        hit = parse_log_line(
            line, fmt, default_tz=tz, response_time_unit=settings.apache_response_time_unit
        )
        if hit is None:
            errors += 1
            continue
        parsed += 1
        if window_start is None or hit.ts < window_start:
            window_start = hit.ts
        if window_end is None or hit.ts > window_end:
            window_end = hit.ts
        if len(sample) < _SAMPLE_SIZE:
            sample.append(
                PreviewHit(
                    ts=hit.ts.isoformat(),
                    method=hit.method,
                    url_path=hit.url_path,
                    url_query=hit.url_query,
                    status=hit.status,
                    response_time_ms=hit.response_time_ms,
                    client_ip=hit.client_ip,
                    user_agent=hit.user_agent[:200],
                    host=hit.host,
                )
            )

    if not stats.rt_units:
        unit_detected = "none"
    elif len(stats.rt_units) > 1:
        unit_detected = "mixed"
    else:
        unit_detected = next(iter(stats.rt_units))

    total = parsed + errors if fmt != LogFormat.UNKNOWN else len(lines)
    return IngestPreviewResponse(
        file_name=file.filename or "upload",
        format=fmt.value,
        lines_read=len(lines),
        parsed=parsed,
        parse_errors=errors if fmt != LogFormat.UNKNOWN else len(lines),
        error_rate=round((errors if fmt != LogFormat.UNKNOWN else len(lines)) / max(1, total), 4),
        truncated=truncated_bytes or len(lines) >= _MAX_PREVIEW_LINES,
        sample=sample,
        window_start=window_start.isoformat() if window_start else None,
        window_end=window_end.isoformat() if window_end else None,
        timezone_offsets_seen=sorted(stats.offsets),
        timezone_naive_lines=stats.naive,
        timezone_assumed=settings.default_log_timezone,
        response_time_unit_detected=unit_detected,
        response_time_values=stats.rt_values,
    )
