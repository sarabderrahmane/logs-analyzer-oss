"""T-B-33 — Helpers d'export (CSV / Excel / Parquet) pour les endpoints
listants.

Utilisation :

    from logs_analyzer.api._export import export_response, export_format_from_request

    fmt = export_format_from_request(request, query_format)
    if fmt is not None:
        return export_response(rows, columns, filename="top-urls", fmt=fmt)
    # sinon : retour JSON normal

Notes :

- ``rows`` peut être :
  * ``list[dict]`` : les clés du 1er dict définissent l'ordre par défaut,
  * ``Iterable[dict]`` (générateur) : streaming pour CSV.
- Format ``parquet`` produit le binaire en mémoire via DuckDB (la session
  écrit ``COPY ... TO output``). Si DuckDB n'est pas dispo on retombe en
  CSV. Pour V1, le CSV streamé est suffisant pour les tailles cibles.
- Excel : limite 1 048 575 lignes (Excel hard-limit) → 422 au-delà.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Iterable, Sequence
from typing import Any, Literal

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from starlette.requests import Request

ExportFormat = Literal["csv", "xlsx", "json", "parquet"]
_VALID_FORMATS: tuple[str, ...] = ("csv", "xlsx", "json", "parquet")
_EXCEL_MAX_ROWS = 1_048_575

EXPORT_EXTENSIONS: dict[ExportFormat, str] = {
    "csv": "csv",
    "xlsx": "xlsx",
    "json": "json",
    "parquet": "parquet",
}

EXPORT_MEDIA_TYPES: dict[ExportFormat, str] = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "json": "application/json; charset=utf-8",
    "parquet": "application/parquet",
}


def export_format_from_request(
    request: Request,
    query_format: str | None,
) -> ExportFormat | None:
    """Détecte le format d'export demandé.

    Priorité :
    1. ``?format=csv|xlsx|parquet`` query param,
    2. header ``Accept`` (text/csv, application/vnd.ms-excel,
       application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,
       application/parquet).

    Si aucun, retourne ``None`` (le caller renvoie JSON par défaut).
    Si ``?format=`` est posé mais invalide → 422.
    """
    if query_format is not None:
        fmt = query_format.lower()
        if fmt not in _VALID_FORMATS:
            raise HTTPException(
                status_code=422,
                detail=f"format must be one of {_VALID_FORMATS}",
            )
        return fmt  # type: ignore[return-value]
    accept = request.headers.get("accept", "")
    accept_low = accept.lower()
    if "text/csv" in accept_low:
        return "csv"
    if (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" in accept_low
        or "application/vnd.ms-excel" in accept_low
    ):
        return "xlsx"
    if "application/parquet" in accept_low or "application/x-parquet" in accept_low:
        return "parquet"
    return None


def _resolve_columns(
    rows: Sequence[dict[str, Any]] | Iterable[dict[str, Any]],
    columns: Sequence[str] | None,
) -> tuple[Sequence[str], Sequence[dict[str, Any]]]:
    """Matérialise rows en list pour pouvoir piocher l'ordre des colonnes."""
    materialized = list(rows)
    if not columns:
        if not materialized:
            return [], materialized
        columns = list(materialized[0].keys())
    return columns, materialized


_CSV_DANGEROUS_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe_value(value: Any) -> Any:
    """Empêche l'injection de formules Excel/Sheets/Calc.

    Les cellules commençant par ``=``, ``+``, ``-``, ``@``, tab ou CR sont
    interprétées comme formules. On préfixe par ``'`` pour forcer le mode
    littéral. Les hits log (url_path, user_agent, referer) viennent
    d'uploads utilisateur et peuvent embarquer des payloads malicieux.
    """
    if not isinstance(value, str):
        return value
    if value.startswith(_CSV_DANGEROUS_PREFIXES):
        return "'" + value
    return value


def _csv_stream(rows: Sequence[dict[str, Any]], columns: Sequence[str]) -> Iterable[bytes]:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(columns), extrasaction="ignore")
    writer.writeheader()
    yield buf.getvalue().encode("utf-8")
    buf.seek(0)
    buf.truncate(0)
    chunk = 0
    for row in rows:
        writer.writerow({k: _csv_safe_value(v) for k, v in row.items()})
        chunk += 1
        if chunk >= 1000:
            yield buf.getvalue().encode("utf-8")
            buf.seek(0)
            buf.truncate(0)
            chunk = 0
    if buf.tell():
        yield buf.getvalue().encode("utf-8")


def _xlsx_bytes(rows: Sequence[dict[str, Any]], columns: Sequence[str]) -> bytes:
    if len(rows) > _EXCEL_MAX_ROWS:
        raise HTTPException(
            status_code=422,
            detail=f"xlsx export exceeds Excel limit ({_EXCEL_MAX_ROWS} rows)",
        )
    from openpyxl import Workbook  # type: ignore[import-untyped]

    wb = Workbook(write_only=True)
    ws = wb.create_sheet("export")
    ws.append(list(columns))
    for row in rows:
        ws.append([row.get(col) for col in columns])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def export_file_bytes(
    rows: Sequence[dict[str, Any]] | Iterable[dict[str, Any]],
    *,
    columns: Sequence[str] | None = None,
    fmt: ExportFormat,
) -> bytes:
    """Rend un export complet en bytes pour les jobs async."""
    cols, materialized = _resolve_columns(rows, columns)
    if fmt == "csv":
        return b"".join(_csv_stream(materialized, cols))
    if fmt == "xlsx":
        return _xlsx_bytes(materialized, cols)
    if fmt == "json":
        data = [{column: row.get(column) for column in cols} for row in materialized]
        return json.dumps(data, ensure_ascii=False).encode("utf-8")
    if fmt == "parquet":
        return _parquet_bytes(materialized, cols)
    raise HTTPException(status_code=422, detail=f"unknown format: {fmt}")


def _parquet_bytes(rows: Sequence[dict[str, Any]], columns: Sequence[str]) -> bytes:
    """Écrit les rows en parquet via DuckDB (présent dans toutes les deps)."""
    import os
    import tempfile

    import duckdb

    if not rows:
        # Fichier parquet vide : DuckDB sait écrire un schéma seul.
        with tempfile.NamedTemporaryFile(delete=False, suffix=".parquet") as tmp:
            path = tmp.name
        try:
            conn = duckdb.connect(":memory:")
            select_cols = ", ".join([f"NULL AS {c}" for c in columns])
            conn.execute(f"COPY (SELECT {select_cols} WHERE 1=0) TO '{path}' (FORMAT PARQUET);")
            conn.close()
            with open(path, "rb") as f:
                return f.read()
        finally:
            os.unlink(path)

    with tempfile.NamedTemporaryFile(delete=False, suffix=".parquet") as tmp:
        path = tmp.name
    try:
        conn = duckdb.connect(":memory:")
        # Construit la table source via INSERT
        col_list = list(columns)
        # Crée la table avec types VARCHAR pour rester simple
        ddl_cols = ", ".join([f"{c} VARCHAR" for c in col_list])
        conn.execute(f"CREATE TABLE _e ({ddl_cols});")
        placeholders = ", ".join(["?"] * len(col_list))
        conn.executemany(
            f"INSERT INTO _e VALUES ({placeholders})",  # noqa: S608
            [
                tuple(None if row.get(c) is None else str(row.get(c)) for c in col_list)
                for row in rows
            ],
        )
        conn.execute(f"COPY _e TO '{path}' (FORMAT PARQUET);")
        conn.close()
        with open(path, "rb") as f:
            return f.read()
    finally:
        os.unlink(path)


def export_response(
    rows: Sequence[dict[str, Any]] | Iterable[dict[str, Any]],
    *,
    columns: Sequence[str] | None = None,
    filename: str = "export",
    fmt: ExportFormat,
) -> StreamingResponse:
    """Renvoie une StreamingResponse au format demandé."""
    cols, materialized = _resolve_columns(rows, columns)
    safe_name = "".join(ch for ch in filename if ch.isalnum() or ch in "-_") or "export"

    if fmt == "csv":
        headers = {"Content-Disposition": f'attachment; filename="{safe_name}.csv"'}
        return StreamingResponse(
            _csv_stream(materialized, cols),
            media_type=EXPORT_MEDIA_TYPES[fmt],
            headers=headers,
        )
    if fmt == "xlsx":
        data = export_file_bytes(materialized, columns=cols, fmt=fmt)
        headers = {
            "Content-Disposition": f'attachment; filename="{safe_name}.xlsx"',
        }
        return StreamingResponse(
            iter([data]),
            media_type=EXPORT_MEDIA_TYPES[fmt],
            headers=headers,
        )
    if fmt == "json":
        data = export_file_bytes(materialized, columns=cols, fmt=fmt)
        headers = {
            "Content-Disposition": f'attachment; filename="{safe_name}.json"',
        }
        return StreamingResponse(
            iter([data]),
            media_type=EXPORT_MEDIA_TYPES[fmt],
            headers=headers,
        )
    if fmt == "parquet":
        data = export_file_bytes(materialized, columns=cols, fmt=fmt)
        headers = {
            "Content-Disposition": f'attachment; filename="{safe_name}.parquet"',
        }
        return StreamingResponse(
            iter([data]),
            media_type=EXPORT_MEDIA_TYPES[fmt],
            headers=headers,
        )
    raise HTTPException(status_code=422, detail=f"unknown format: {fmt}")
