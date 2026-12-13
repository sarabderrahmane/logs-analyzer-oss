"""Unit tests pour le service d'import CrawlObserver (Phase A)."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from logs_analyzer import metadata
from logs_analyzer.services.crawlobserver_import import (
    import_crawlobserver_export,
    list_imports,
)
from logs_analyzer.storage import (
    init_db,
    session_db_connection,
)


def _write_jsonl_gz(path: Path, records: list[dict]) -> None:
    with gzip.open(path, "wb") as f:
        for r in records:
            f.write(json.dumps(r).encode("utf-8") + b"\n")


def _records_basic() -> list[dict]:
    return [
        {
            "t": "meta",
            "v": 1,
            "session": {
                "id": "co-session-42",
                "started_at": "2026-04-10T13:00:00Z",
                "finished_at": "2026-04-10T14:00:00Z",
                "status": "completed",
                "seed_urls": ["https://example.com/"],
                "config": "",
                "pages_crawled": 4,
                "user_agent": "CrawlObserver/1.0",
            },
        },
        {
            "t": "page",
            "d": {
                "url": "https://example.com/produits/chaussures-running",
                "final_url": "https://example.com/produits/chaussures-running",
                "status_code": 200,
                "content_type": "text/html",
                "title": "Chaussures Running",
                "title_length": 18,
                "canonical": "https://example.com/produits/chaussures-running",
                "canonical_is_self": True,
                "is_indexable": True,
                "index_reason": "ok",
                "meta_robots": "index,follow",
                "h1": ["Chaussures Running"],
                "h2": ["Modèles"],
                "word_count": 850,
                "internal_links_out": 12,
                "external_links_out": 1,
                "images_count": 5,
                "images_no_alt": 0,
                "schema_types": ["Product"],
                "lang": "fr",
                "depth": 1,
                "found_on": "https://example.com/",
                "pagerank": 0.5,
                "crawled_at": "2026-04-10T13:30:00Z",
            },
        },
        {
            "t": "page",
            "d": {
                "url": "https://example.com/admin/secret",
                "status_code": 200,
                "is_indexable": False,
                "index_reason": "noindex",
                "canonical_is_self": True,
                "depth": 3,
                "pagerank": 0.1,
            },
        },
        {
            "t": "page",
            "d": {
                "url": "https://example.com/a-propos",
                "status_code": 200,
                "is_indexable": True,
                "canonical_is_self": True,
                "depth": 1,
                "pagerank": 0.4,
            },
        },
        {
            "t": "link",
            "d": {
                "source_url": "https://example.com/",
                "target_url": "https://example.com/produits/chaussures-running",
                "anchor_text": "Chaussures running",
                "rel": "",
                "is_internal": True,
                "tag": "a",
            },
        },
        {
            "t": "robots",
            "d": {
                "host": "example.com",
                "status_code": 200,
                "content": "User-agent: *\nAllow: /",
                "fetched_at": "2026-04-10T13:00:00Z",
            },
        },
        {
            "t": "sitemap",
            "d": {
                "url": "https://example.com/sitemap.xml",
                "type": "urlset",
                "url_count": 2,
                "status_code": 200,
                "fetched_at": "2026-04-10T13:00:00Z",
            },
        },
        {
            "t": "sitemap_url",
            "d": {
                "sitemap_url": "https://example.com/sitemap.xml",
                "loc": "https://example.com/produits/chaussures-running",
            },
        },
        {
            "t": "sitemap_url",
            "d": {
                "sitemap_url": "https://example.com/sitemap.xml",
                "loc": "https://example.com/a-propos",
            },
        },
        # Ligne avec type inconnu — doit être ignorée et comptée.
        {"t": "future_record", "d": {}},
    ]


def test_import_parses_all_record_types(tmp_data_dir, tmp_path: Path) -> None:
    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)

    f = tmp_path / "co-export.jsonl.gz"
    _write_jsonl_gz(f, _records_basic())

    result = import_crawlobserver_export(
        log_session_id=sess.id,
        file_path=f,
        label="manual upload",
    )

    assert result.pages == 3
    assert result.links == 1
    assert result.robots == 1
    assert result.sitemaps == 1
    assert result.sitemap_urls == 2
    assert result.unknown_records == 1
    assert result.invalid_records == 0
    assert result.external_session_id == "co-session-42"
    assert result.duration_ms >= 0


def test_import_url_full_hash_matches_log_hits(tmp_data_dir, tmp_path: Path) -> None:
    """Le hash (path, query) doit être identique entre log_hits et crawl_pages."""
    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)

    f = tmp_path / "co.jsonl.gz"
    _write_jsonl_gz(f, _records_basic())

    import_crawlobserver_export(log_session_id=sess.id, file_path=f)

    from logs_analyzer.storage import url_full_hash

    expected = str(url_full_hash("/produits/chaussures-running", ""))
    with session_db_connection(sess.id, read_only=True) as conn:
        row = conn.execute(
            "SELECT url_full_hash FROM crawl_pages WHERE url_path = '/produits/chaussures-running'"
        ).fetchone()
    assert row is not None
    assert str(row[0]) == expected


def test_replace_existing_purges_previous(tmp_data_dir, tmp_path: Path) -> None:
    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)

    f1 = tmp_path / "co1.jsonl.gz"
    _write_jsonl_gz(f1, _records_basic())
    f2 = tmp_path / "co2.jsonl.gz"
    _write_jsonl_gz(
        f2,
        [
            {
                "t": "meta",
                "v": 1,
                "session": {
                    "id": "second",
                    "started_at": "2026-04-11T00:00:00Z",
                    "finished_at": "2026-04-11T01:00:00Z",
                    "status": "completed",
                    "seed_urls": [],
                    "config": "",
                    "pages_crawled": 1,
                    "user_agent": "x",
                },
            },
            {
                "t": "page",
                "d": {
                    "url": "https://example.com/only-page",
                    "status_code": 200,
                    "is_indexable": True,
                    "depth": 0,
                    "pagerank": 1.0,
                },
            },
        ],
    )

    import_crawlobserver_export(log_session_id=sess.id, file_path=f1, replace_existing=True)
    import_crawlobserver_export(log_session_id=sess.id, file_path=f2, replace_existing=True)

    with session_db_connection(sess.id, read_only=True) as conn:
        n_imports = conn.execute("SELECT COUNT(*) FROM crawl_imports").fetchone()[0]
        n_pages = conn.execute("SELECT COUNT(*) FROM crawl_pages").fetchone()[0]
    assert n_imports == 1
    assert n_pages == 1


def test_invalid_json_lines_are_counted(tmp_data_dir, tmp_path: Path) -> None:
    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)

    f = tmp_path / "bad.jsonl.gz"
    with gzip.open(f, "wb") as g:
        g.write(b'{"t":"page","d":{"url":"https://e.com/ok","status_code":200}}\n')
        g.write(b"not json at all\n")
        g.write(b'{"t":"page","d":{"url":"","status_code":200}}\n')  # invalide (url vide)
        g.write(b"\n")  # ligne vide

    result = import_crawlobserver_export(log_session_id=sess.id, file_path=f)
    assert result.pages == 1
    assert result.invalid_records == 2


def test_list_imports_returns_imports_desc(tmp_data_dir, tmp_path: Path) -> None:
    sess = metadata.create_session(label="t", site_url="https://example.com")
    init_db(sess.id)
    f = tmp_path / "co.jsonl.gz"
    _write_jsonl_gz(f, _records_basic())
    import_crawlobserver_export(log_session_id=sess.id, file_path=f, label="r1")

    rows = list_imports(sess.id)
    assert len(rows) == 1
    assert rows[0]["label"] == "r1"
    assert rows[0]["pages_count"] == 3
