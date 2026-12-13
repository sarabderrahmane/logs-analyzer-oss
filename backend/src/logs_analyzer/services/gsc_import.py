"""Service d'import d'un export Google Search Console (Phase E).

Accepte les CSV exportés depuis l'UI GSC :

- **Pages** : colonnes ``Page,Clicks,Impressions,CTR,Position`` (ou
  équivalent FR : ``Page,Clics,Impressions,CTR,Position``).
- **Queries** : colonnes ``Query,Clicks,Impressions,CTR,Position`` (FR :
  ``Requête,Clics,…``).

Auto-détection par header de la première ligne. CTR peut être en
pourcentage (``2.5%`` / ``0,025``) — le parser normalise en ratio 0-1.

L'import streame ligne par ligne (csv.DictReader) et insère par batch
dans :class:`gsc_pages` ou :class:`gsc_queries`. Le hash URL réutilise
``storage.url_full_hash`` pour permettre les jointures avec ``log_hits``
et ``crawl_pages``.
"""

from __future__ import annotations

import csv
import io
import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import structlog

from logs_analyzer.storage import (
    bulk_insert_via_copy,
    init_db,
    session_db_connection,
    url_full_hash,
)

log = structlog.get_logger()


PAGE_BATCH = 2000
QUERY_BATCH = 2000


# ---------------------------------------------------------------------------
# Result
# ---------------------------------------------------------------------------


@dataclass
class GscImportResult:
    import_id: str
    kind: str
    rows: int = 0
    duration_ms: int = 0
    invalid_rows: int = 0
    warnings: list[str] = field(default_factory=list)
    file_name: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "import_id": self.import_id,
            "kind": self.kind,
            "rows": self.rows,
            "duration_ms": self.duration_ms,
            "invalid_rows": self.invalid_rows,
            "warnings": self.warnings[:50],
            "file_name": self.file_name,
        }


# ---------------------------------------------------------------------------
# Header detection
# ---------------------------------------------------------------------------


_PAGE_KEYS: frozenset[str] = frozenset({"page", "url", "page url"})
_QUERY_KEYS: frozenset[str] = frozenset({"query", "requête", "requete", "query string"})
_CLICKS_KEYS: frozenset[str] = frozenset({"clicks", "clics"})
_IMP_KEYS: frozenset[str] = frozenset({"impressions"})
_CTR_KEYS: frozenset[str] = frozenset({"ctr"})
_POS_KEYS: frozenset[str] = frozenset({"position", "average position", "position moyenne"})


def _norm(s: str) -> str:
    return s.strip().lower()


def _find_col(fieldnames: list[str], candidates: frozenset[str]) -> str | None:
    for f in fieldnames:
        if _norm(f) in candidates:
            return f
    return None


def _detect_kind(fieldnames: list[str]) -> str:
    has_page = _find_col(fieldnames, _PAGE_KEYS) is not None
    has_query = _find_col(fieldnames, _QUERY_KEYS) is not None
    if has_page and not has_query:
        return "pages"
    if has_query and not has_page:
        return "queries"
    if has_page and has_query:
        # Fichier combo (export API). On considère "queries" car la jointure
        # sur Page existe en interne via url_full_hash dans gsc_pages.
        return "queries"
    raise ValueError(
        "GSC export header not recognized. Expected at least 'Page' or 'Query'/'Requête'."
    )


# ---------------------------------------------------------------------------
# Value parsing
# ---------------------------------------------------------------------------


def _parse_int(value: Any) -> int:
    if value is None:
        return 0
    s = str(value).strip().replace(" ", "").replace("\xa0", "")
    if not s:
        return 0
    s = s.replace(",", "").replace(" ", "")
    try:
        return int(float(s))
    except ValueError:
        return 0


_FLOAT_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?")


def _parse_float(value: Any) -> float | None:
    if value is None:
        return None
    s = str(value).strip()
    if not s or s.lower() in ("n/a", "—", "-"):
        return None
    m = _FLOAT_RE.search(s)
    if not m:
        return None
    raw = m.group(0).replace(",", ".")
    try:
        return float(raw)
    except ValueError:
        return None


def _parse_ctr(value: Any) -> float | None:
    """Normalise un CTR en ratio 0-1.

    Accepte ``2.5%`` (=0.025), ``2,5%`` (FR), ``0.025``, ``25.0`` (déjà %).
    Convention : si la valeur > 1, on suppose un pourcentage et on divise.
    """
    f = _parse_float(value)
    if f is None:
        return None
    if "%" in str(value):
        return f / 100.0
    if f > 1.0:
        return f / 100.0
    return f


def _split_url(page_url: str) -> tuple[str, str]:
    parts = urlsplit(page_url)
    return parts.path or "/", parts.query or ""


# ---------------------------------------------------------------------------
# Open + sniff (handles BOM)
# ---------------------------------------------------------------------------


def _open_csv(file_path: Path) -> io.TextIOBase:
    """Ouvre un CSV en text mode UTF-8-sig (mange le BOM Excel)."""
    return open(file_path, encoding="utf-8-sig", newline="", errors="replace")


def _sniff_dialect(sample: str) -> type[csv.Dialect]:
    """Détecte le séparateur (`,` ou `;` selon export FR/EN)."""
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        # Default GSC = comma
        return csv.excel


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def import_gsc_csv(
    *,
    log_session_id: str,
    file_path: Path,
    label: str | None = None,
    file_name: str | None = None,
) -> GscImportResult:
    """Importe un CSV GSC (Pages ou Queries) dans la session DuckDB.

    Auto-détecte le type. Stream-friendly : ne charge jamais le fichier
    entier en mémoire.
    """
    init_db(log_session_id)
    started = time.monotonic()
    import_id = str(uuid.uuid4())
    result = GscImportResult(
        import_id=import_id,
        kind="unknown",
        file_name=file_name or file_path.name,
    )

    page_buf: list[tuple[Any, ...]] = []
    query_buf: list[tuple[Any, ...]] = []

    with _open_csv(file_path) as fh:
        head = fh.read(4096)
        fh.seek(0)
        dialect = _sniff_dialect(head)
        reader = csv.DictReader(fh, dialect=dialect)
        if not reader.fieldnames:
            raise ValueError("GSC CSV is empty")
        kind = _detect_kind(list(reader.fieldnames))
        result.kind = kind

        page_col = _find_col(list(reader.fieldnames), _PAGE_KEYS)
        query_col = _find_col(list(reader.fieldnames), _QUERY_KEYS)
        clicks_col = _find_col(list(reader.fieldnames), _CLICKS_KEYS)
        imp_col = _find_col(list(reader.fieldnames), _IMP_KEYS)
        ctr_col = _find_col(list(reader.fieldnames), _CTR_KEYS)
        pos_col = _find_col(list(reader.fieldnames), _POS_KEYS)

        with session_db_connection(log_session_id) as conn:
            conn.execute(
                """
                INSERT INTO gsc_imports (
                    id, source, kind, label, file_name, imported_at,
                    row_count, duration_ms, warnings
                ) VALUES (?, 'csv', ?, ?, ?, CURRENT_TIMESTAMP, 0, NULL, NULL)
                """,
                (import_id, kind, label, result.file_name),
            )

            def _flush() -> None:
                # COPY FROM csv (bulk_insert_via_copy) — cf storage.py pour
                # le contournement de la regression executemany de DuckDB 1.5.
                if page_buf:
                    bulk_insert_via_copy(
                        conn,
                        "gsc_pages",
                        (
                            "import_id",
                            "page_url",
                            "url_path",
                            "url_query",
                            "url_full_hash",
                            "clicks",
                            "impressions",
                            "ctr",
                            "position",
                        ),
                        [
                            (r[0], r[1], r[2], r[3], str(r[4]), r[5], r[6], r[7], r[8])
                            for r in page_buf
                        ],
                    )
                    page_buf.clear()
                if query_buf:
                    bulk_insert_via_copy(
                        conn,
                        "gsc_queries",
                        ("import_id", "query", "clicks", "impressions", "ctr", "position"),
                        list(query_buf),
                    )
                    query_buf.clear()

            for row in reader:
                if kind == "pages":
                    page = (row.get(page_col) or "").strip() if page_col else ""
                    if not page:
                        result.invalid_rows += 1
                        continue
                    path, query = _split_url(page)
                    page_buf.append(
                        (
                            import_id,
                            page,
                            path,
                            query,
                            url_full_hash(path, query),
                            _parse_int(row.get(clicks_col) if clicks_col else 0),
                            _parse_int(row.get(imp_col) if imp_col else 0),
                            _parse_ctr(row.get(ctr_col) if ctr_col else None),
                            _parse_float(row.get(pos_col) if pos_col else None),
                        )
                    )
                    if len(page_buf) >= PAGE_BATCH:
                        _flush()
                else:  # queries
                    q = (row.get(query_col) or "").strip() if query_col else ""
                    if not q:
                        result.invalid_rows += 1
                        continue
                    query_buf.append(
                        (
                            import_id,
                            q[:500],
                            _parse_int(row.get(clicks_col) if clicks_col else 0),
                            _parse_int(row.get(imp_col) if imp_col else 0),
                            _parse_ctr(row.get(ctr_col) if ctr_col else None),
                            _parse_float(row.get(pos_col) if pos_col else None),
                        )
                    )
                    if len(query_buf) >= QUERY_BATCH:
                        _flush()
                result.rows += 1
            _flush()

            result.duration_ms = int((time.monotonic() - started) * 1000)
            conn.execute(
                """
                UPDATE gsc_imports
                SET row_count = ?, duration_ms = ?
                WHERE id = ?
                """,
                (result.rows, result.duration_ms, import_id),
            )

    log.info(
        "gsc.import_done",
        session_id=log_session_id,
        kind=kind,
        rows=result.rows,
        invalid=result.invalid_rows,
        duration_ms=result.duration_ms,
    )
    return result


def list_gsc_imports(log_session_id: str) -> list[dict[str, Any]]:
    init_db(log_session_id)
    with session_db_connection(log_session_id, read_only=True) as conn:
        cur = conn.execute(
            """
            SELECT id, source, kind, label, file_name, imported_at,
                   row_count, duration_ms
            FROM gsc_imports
            ORDER BY imported_at DESC
            """
        )
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]
    for r in rows:
        if r.get("id") is not None:
            r["id"] = str(r["id"])
        if r.get("imported_at") is not None:
            r["imported_at"] = r["imported_at"].isoformat()
    return rows
