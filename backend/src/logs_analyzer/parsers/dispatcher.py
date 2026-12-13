"""Dispatcher : auto-détection du format + stream parsing gzip-aware.

T-B-05 : propage `default_tz` aux parsers Apache et JSON pour rendre
toute la chaîne timezone-aware.

T-B-06 : protection bombe gzip — `_GzipBombGuard` enrobe la lecture
décompressée et lève `GzipBombError` au-delà du ratio ou du plafond
défini dans les settings.
"""

from __future__ import annotations

import contextlib
import gzip
import io
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, timezone, tzinfo
from enum import StrEnum
from pathlib import Path
from typing import IO
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import structlog

from logs_analyzer.config import get_settings
from logs_analyzer.parsers.apache_combined import (
    parse_apache_combined,
    sniff_apache_combined,
)
from logs_analyzer.parsers.json_lines import (
    parse_json_line,
    sniff_json_line,
)
from logs_analyzer.schema import LogHit

log = structlog.get_logger()


class GzipBombError(ValueError):
    """Levée quand la décompression dépasse le plafond ou le ratio configuré."""


class LogFormat(StrEnum):
    APACHE_COMBINED = "apache_combined"
    JSON_LINES = "json_lines"
    UNKNOWN = "unknown"


# ---------------------------------------------------------------------------
# Phase D — Log Manager : reporting des erreurs ligne par ligne
# ---------------------------------------------------------------------------


@dataclass
class LogParseError:
    """Une ligne rejetée par le parser, capturée pour le Log Manager."""

    line_number: int
    raw_line: str
    reason: str


ParseErrorCallback = Callable[[LogParseError], None]
FormatCallback = Callable[[str], None]


# ---------------------------------------------------------------------------
# Timezone resolution
# ---------------------------------------------------------------------------


def resolve_timezone(raw: str) -> tzinfo:
    """Résout `UTC`, un offset ISO (`+02:00`) ou un nom IANA en ``tzinfo``.

    Strict : lève ``ValueError`` si la valeur est inconnue — utilisé par
    l'API pour valider un override utilisateur (phase 5.2 étape 3). Les
    zones IANA passent par ``zoneinfo`` : les changements d'heure (DST)
    sont appliqués selon la date de chaque ligne de log (audit P1).
    """
    value = raw.strip()
    if value.upper() == "UTC" or value == "+00:00" or value == "Z":
        return UTC
    # Offset ISO: ±HH:MM
    if (
        len(value) == 6
        and value[0] in ("+", "-")
        and value[1:3].isdigit()
        and value[3] == ":"
        and value[4:6].isdigit()
    ):
        from datetime import timedelta

        sign = 1 if value[0] == "+" else -1
        hh = int(value[1:3])
        mm = int(value[4:6])
        if hh > 23 or mm > 59:
            raise ValueError(f"invalid timezone offset: {raw!r}")
        return timezone(sign * timedelta(hours=hh, minutes=mm))
    # Nom IANA (Europe/Paris, America/New_York, ...)
    try:
        return ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, KeyError) as exc:
        raise ValueError(f"unknown timezone: {raw!r}") from exc


def _resolve_default_tz() -> tzinfo:
    """``Settings.default_log_timezone`` → ``tzinfo``, fallback UTC + warning."""
    raw = get_settings().default_log_timezone
    try:
        return resolve_timezone(raw)
    except ValueError:
        log.warning(
            "logs.invalid_default_log_timezone",
            value=raw,
            action="fallback_to_utc",
        )
        return UTC


# ---------------------------------------------------------------------------
# Format detection
# ---------------------------------------------------------------------------


def detect_format(sample_lines: list[str]) -> LogFormat:
    """Détecte le format à partir des premières lignes non-vides.

    Stratégie : chaque sniffer vote ; format gagnant = majorité absolue.
    """
    if not sample_lines:
        return LogFormat.UNKNOWN
    apache_votes = sum(1 for li in sample_lines if sniff_apache_combined(li))
    json_votes = sum(1 for li in sample_lines if sniff_json_line(li))

    threshold = max(1, len(sample_lines) // 2)
    if apache_votes >= threshold and apache_votes >= json_votes:
        return LogFormat.APACHE_COMBINED
    if json_votes >= threshold:
        return LogFormat.JSON_LINES
    return LogFormat.UNKNOWN


def parse_log_line(
    line: str,
    fmt: LogFormat,
    *,
    default_tz: tzinfo = UTC,
    response_time_unit: str = "auto",
) -> LogHit | None:
    if fmt == LogFormat.APACHE_COMBINED:
        return parse_apache_combined(
            line, default_tz=default_tz, response_time_unit=response_time_unit
        )
    if fmt == LogFormat.JSON_LINES:
        return parse_json_line(line, default_tz=default_tz)
    return None


# ---------------------------------------------------------------------------
# Gzip bomb protection
# ---------------------------------------------------------------------------


class _GzipBombGuard(io.RawIOBase):
    """Wrapper binaire qui surveille décompression vs taille compressée.

    - Lève ``GzipBombError`` si décompressé > ``max_decompressed_bytes``.
    - Lève ``GzipBombError`` si ratio (decompressed/compressed) > ``max_ratio``
      *après* le 1er MB décompressé (pour éviter les faux positifs sur de
      petits fichiers très répétitifs).
    """

    _RATIO_GRACE_BYTES: int = 1 * 1024 * 1024  # 1 MB

    def __init__(
        self,
        compressed_path: Path,
        max_decompressed_bytes: int,
        max_ratio: float,
    ) -> None:
        self._compressed_size = max(1, compressed_path.stat().st_size)
        self._max_decompressed = max_decompressed_bytes
        self._max_ratio = max_ratio
        self._inner: gzip.GzipFile = gzip.open(compressed_path, "rb")  # noqa: SIM115 — closé explicitement dans .close()
        self._decompressed = 0
        self._closed = False

    def readable(self) -> bool:
        return True

    def readinto(self, b: object) -> int:
        # Implementation simplifiée : déléguer via read()
        chunk = self.read(len(b))  # type: ignore[arg-type]
        n = len(chunk)
        b[:n] = chunk  # type: ignore[index]
        return n

    def read(self, size: int = -1) -> bytes:
        chunk = self._inner.read(size if size != -1 else 65536)
        if not chunk:
            return b""
        self._decompressed += len(chunk)
        if self._decompressed > self._max_decompressed:
            raise GzipBombError(
                f"Décompression dépasse le plafond "
                f"({self._decompressed} > {self._max_decompressed} octets)."
            )
        if self._decompressed > self._RATIO_GRACE_BYTES:
            ratio = self._decompressed / self._compressed_size
            if ratio > self._max_ratio:
                raise GzipBombError(
                    f"Ratio de décompression {ratio:.1f}× dépasse "
                    f"le seuil {self._max_ratio}× — bombe gzip suspectée."
                )
        return chunk

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            try:
                self._inner.close()
            finally:
                super().close()


def _open_log_file(path: Path) -> IO[str]:
    """Ouvre un fichier de logs en lecture texte, gzip-aware.

    Pour les `.gz` / `.gzip`, la lecture est protégée contre les bombes
    via :class:`_GzipBombGuard` (cf. T-B-06). Les fichiers texte simples
    passent directement.
    """
    if path.suffix.lower() in (".gz", ".gzip"):
        settings = get_settings()
        guard = _GzipBombGuard(
            path,
            max_decompressed_bytes=settings.max_decompressed_bytes,
            max_ratio=settings.max_compression_ratio,
        )
        # io.TextIOWrapper gère le decoding ligne à ligne, restant streaming.
        return io.TextIOWrapper(io.BufferedReader(guard), encoding="utf-8", errors="replace")
    return path.open("r", encoding="utf-8", errors="replace")


# ---------------------------------------------------------------------------
# Main entry
# ---------------------------------------------------------------------------


def stream_parse(
    path: Path,
    *,
    sample_size: int = 50,
    max_parse_failures_pct: float = 0.10,
    default_tz: tzinfo | None = None,
    response_time_unit: str | None = None,
    on_error: ParseErrorCallback | None = None,
    on_format: FormatCallback | None = None,
) -> Iterator[LogHit]:
    """Stream-parse un fichier de logs, yield un LogHit valide par ligne.

    Auto-détecte le format sur ``sample_size`` lignes, puis parse tout le
    fichier. Lève ``ValueError`` si le format reste introuvable ou si le
    taux d'échec dépasse ``max_parse_failures_pct``.

    ``default_tz`` est appliqué aux logs Apache sans offset et aux logs
    JSON avec timestamps naïfs. Par défaut, lit les settings (offset ISO
    ou zone IANA). ``response_time_unit`` (``auto|s|ms|us``) contrôle
    l'interprétation du champ temps Apache/Nginx ; défaut = settings.

    Phase D — Log Manager :
    - ``on_error`` : appelé pour chaque ligne rejetée (parse failure).
    - ``on_format`` : appelé une fois avec le format détecté avant le stream.

    Les callbacks ne doivent pas lever : toute exception y est swallow-ée
    silencieusement pour ne jamais casser l'ingestion.
    """
    tz = default_tz if default_tz is not None else _resolve_default_tz()
    rt_unit = (
        response_time_unit
        if response_time_unit is not None
        else get_settings().apache_response_time_unit
    )

    # Échantillonnage du format
    sample: list[str] = []
    with _open_log_file(path) as fh:
        for raw in fh:
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            sample.append(s)
            if len(sample) >= sample_size:
                break

    fmt = detect_format(sample)
    if fmt == LogFormat.UNKNOWN:
        raise ValueError(
            f"Format de logs non reconnu sur {path.name}. "
            f"Première ligne échantillon : {sample[0][:200] if sample else '(vide)'}"
        )

    if on_format is not None:
        with contextlib.suppress(Exception):
            on_format(fmt.value)

    log.info("logs.format_detected", path=str(path), format=fmt.value)

    total = 0
    failed = 0
    line_no = 0
    with _open_log_file(path) as fh:
        for raw in fh:
            line_no += 1
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            total += 1
            hit = parse_log_line(s, fmt, default_tz=tz, response_time_unit=rt_unit)
            if hit is None:
                failed += 1
                if on_error is not None:
                    with contextlib.suppress(Exception):
                        on_error(
                            LogParseError(
                                line_number=line_no,
                                raw_line=s[:1000],
                                reason=f"parse_failed:{fmt.value}",
                            )
                        )
                continue
            yield hit

    if total == 0:
        raise ValueError(f"Fichier de logs vide : {path.name}")

    failure_rate = failed / total
    if failure_rate > max_parse_failures_pct:
        raise ValueError(
            f"Taux d'échec parsing trop élevé : {failure_rate:.1%} ({failed}/{total} lignes)."
        )
    log.info(
        "logs.parse_done",
        path=str(path),
        total=total,
        failed=failed,
        failure_rate=round(failure_rate, 4),
    )
