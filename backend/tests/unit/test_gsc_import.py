"""Unit tests pour l'import CSV GSC (Phase E)."""

from __future__ import annotations

from pathlib import Path

import pytest

from logs_analyzer import metadata
from logs_analyzer.services.gsc_import import (
    _detect_kind,
    _parse_ctr,
    _parse_float,
    _parse_int,
    import_gsc_csv,
    list_gsc_imports,
)
from logs_analyzer.storage import session_db_connection


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_detect_kind_pages() -> None:
    assert _detect_kind(["Page", "Clicks", "Impressions", "CTR", "Position"]) == "pages"


def test_detect_kind_queries() -> None:
    assert _detect_kind(["Query", "Clicks", "Impressions", "CTR", "Position"]) == "queries"


def test_detect_kind_french() -> None:
    assert _detect_kind(["Requête", "Clics", "Impressions", "CTR", "Position"]) == "queries"


def test_detect_kind_unknown() -> None:
    with pytest.raises(ValueError):
        _detect_kind(["Foo", "Bar"])


def test_parse_int_handles_thousand_separators() -> None:
    assert _parse_int("1,234") == 1234
    assert _parse_int("1 234") == 1234
    assert _parse_int("") == 0
    assert _parse_int(None) == 0


def test_parse_float_handles_french_decimal() -> None:
    assert _parse_float("3,14") == pytest.approx(3.14)
    assert _parse_float("3.14") == pytest.approx(3.14)
    assert _parse_float("") is None
    assert _parse_float("n/a") is None


def test_parse_ctr_normalizes_to_ratio() -> None:
    assert _parse_ctr("2.5%") == pytest.approx(0.025)
    assert _parse_ctr("2,5%") == pytest.approx(0.025)
    assert _parse_ctr("0.025") == pytest.approx(0.025)
    # Pas de % mais > 1 → suppose pourcentage
    assert _parse_ctr("25") == pytest.approx(0.25)


def test_import_pages_csv(tmp_data_dir, tmp_path: Path) -> None:
    sess = metadata.create_session(label="t", site_url="https://example.com")
    csv_text = (
        "Page,Clicks,Impressions,CTR,Position\n"
        "https://example.com/produits/chaussures-running,10,200,5.0%,4.5\n"
        "https://example.com/blog/article,2,50,4.0%,8.2\n"
        "https://example.com/a-propos,0,5,0.0%,30.0\n"
    )
    f = _write(tmp_path / "gsc-pages.csv", csv_text)
    result = import_gsc_csv(
        log_session_id=sess.id, file_path=f, label="prod", file_name="gsc-pages.csv"
    )
    assert result.kind == "pages"
    assert result.rows == 3
    assert result.invalid_rows == 0

    with session_db_connection(sess.id, read_only=True) as conn:
        n = conn.execute("SELECT COUNT(*) FROM gsc_pages").fetchone()[0]
    assert n == 3


def test_import_queries_csv(tmp_data_dir, tmp_path: Path) -> None:
    sess = metadata.create_session(label="t", site_url="https://example.com")
    csv_text = (
        "Query,Clicks,Impressions,CTR,Position\n"
        "chaussures running,15,300,5.0%,3.2\n"
        "trail shoes,2,80,2.5%,9.8\n"
    )
    f = _write(tmp_path / "gsc-queries.csv", csv_text)
    result = import_gsc_csv(log_session_id=sess.id, file_path=f)
    assert result.kind == "queries"
    assert result.rows == 2

    with session_db_connection(sess.id, read_only=True) as conn:
        rows = conn.execute("SELECT query, clicks FROM gsc_queries ORDER BY clicks DESC").fetchall()
    assert rows == [("chaussures running", 15), ("trail shoes", 2)]


def test_import_url_full_hash_matches_log_hits(tmp_data_dir, tmp_path: Path) -> None:
    sess = metadata.create_session(label="t", site_url="https://example.com")
    csv_text = (
        "Page,Clicks,Impressions,CTR,Position\n"
        "https://example.com/produits/chaussures-running,10,200,5.0%,4.5\n"
    )
    f = _write(tmp_path / "g.csv", csv_text)
    import_gsc_csv(log_session_id=sess.id, file_path=f)

    from logs_analyzer.storage import url_full_hash

    expected = str(url_full_hash("/produits/chaussures-running", ""))
    with session_db_connection(sess.id, read_only=True) as conn:
        row = conn.execute(
            "SELECT url_full_hash FROM gsc_pages WHERE page_url LIKE '%chaussures-running%'"
        ).fetchone()
    assert row is not None
    assert str(row[0]) == expected


def test_import_invalid_rows_counted(tmp_data_dir, tmp_path: Path) -> None:
    sess = metadata.create_session(label="t", site_url="https://example.com")
    csv_text = (
        "Page,Clicks,Impressions,CTR,Position\n"
        "https://example.com/ok,10,200,5%,4\n"
        ",0,0,0%,0\n"  # ligne invalide (page vide)
    )
    f = _write(tmp_path / "g.csv", csv_text)
    result = import_gsc_csv(log_session_id=sess.id, file_path=f)
    assert result.rows == 1
    assert result.invalid_rows == 1


def test_list_gsc_imports(tmp_data_dir, tmp_path: Path) -> None:
    sess = metadata.create_session(label="t", site_url="https://example.com")
    csv_text = "Page,Clicks,Impressions,CTR,Position\nhttps://x.com/a,1,2,3%,4\n"
    f = _write(tmp_path / "g.csv", csv_text)
    import_gsc_csv(log_session_id=sess.id, file_path=f, label="r1")

    rows = list_gsc_imports(sess.id)
    assert len(rows) == 1
    assert rows[0]["label"] == "r1"
    assert rows[0]["row_count"] == 1
    assert rows[0]["kind"] == "pages"


def test_import_handles_utf8_bom(tmp_data_dir, tmp_path: Path) -> None:
    """Excel ajoute un BOM UTF-8 que csv.DictReader ne mange pas → utf-8-sig."""
    sess = metadata.create_session(label="t", site_url="https://example.com")
    f = tmp_path / "bom.csv"
    f.write_bytes(
        b"\xef\xbb\xbfPage,Clicks,Impressions,CTR,Position\nhttps://example.com/x,1,2,3%,4\n"
    )
    result = import_gsc_csv(log_session_id=sess.id, file_path=f)
    assert result.rows == 1
    assert result.kind == "pages"
