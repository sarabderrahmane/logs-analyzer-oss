"""Tests T-B-09 : hash URL 128-bit (UUID) collision-safe."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest

from logs_analyzer.storage import (
    init_db,
    insert_hits,
    session_db_connection,
    url_full_hash,
)


def test_hash_returns_uuid() -> None:
    h = url_full_hash("/produits/x", "")
    assert isinstance(h, uuid.UUID)


def test_hash_deterministic() -> None:
    """Même URL → même hash (idempotence)."""
    h1 = url_full_hash("/x", "q=1")
    h2 = url_full_hash("/x", "q=1")
    assert h1 == h2


def test_hash_distinguishes_path_vs_query() -> None:
    h_path = url_full_hash("/x?q=1", "")
    h_query = url_full_hash("/x", "q=1")
    assert h_path != h_query


def test_hash_length_128_bits() -> None:
    """blake2b(digest_size=16) = 128-bit. UUID = 16 octets."""
    h = url_full_hash("/x", "")
    assert len(h.bytes) == 16


def test_hash_no_collision_on_close_inputs() -> None:
    """Vérifie qu'on n'a pas de collision triviale sur des inputs proches."""
    seen: set[uuid.UUID] = set()
    for i in range(10_000):
        h = url_full_hash(f"/products/{i}", "")
        assert h not in seen, f"collision sur i={i}"
        seen.add(h)


def test_storage_persists_uuid_correctly(tmp_data_dir: Path, session_factory) -> None:
    """Round-trip DuckDB : insère un hit, le récupère, hash identique."""
    from datetime import UTC, datetime

    from logs_analyzer.schema import LogHit

    sid = session_factory()
    init_db(sid)

    hit = LogHit(
        ts=datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC),
        method="GET",
        url_path="/produits/test",
        url_query="ref=abc",
        status=200,
        client_ip="1.2.3.4",
        user_agent="agent/1.0",
    )
    insert_hits(sid, [hit])

    expected = url_full_hash("/produits/test", "ref=abc")
    with session_db_connection(sid, read_only=True) as conn:
        rows = conn.execute(
            "SELECT url_full_hash FROM log_hits WHERE url_path = ?",
            ("/produits/test",),
        ).fetchall()
    assert len(rows) == 1
    # DuckDB UUID round-trip
    assert uuid.UUID(str(rows[0][0])) == expected


def test_storage_unique_urls_count(tmp_data_dir: Path, session_factory) -> None:
    """COUNT DISTINCT url_full_hash compte correctement avec UUID."""
    from datetime import UTC, datetime

    from logs_analyzer.schema import LogHit

    sid = session_factory()
    init_db(sid)
    base_ts = datetime(2026, 4, 10, 14, 0, 0, tzinfo=UTC)
    hits = [
        LogHit(
            ts=base_ts,
            method="GET",
            url_path=f"/p/{i}",
            url_query="",
            status=200,
            client_ip="1.2.3.4",
            user_agent="agent",
        )
        for i in range(50)
    ]
    # Doublons : on insère deux fois la même URL → pas comptée double en DISTINCT
    hits.extend(hits[:10])
    insert_hits(sid, hits)

    with session_db_connection(sid, read_only=True) as conn:
        n = conn.execute("SELECT COUNT(DISTINCT url_full_hash) FROM log_hits").fetchone()
    assert n is not None
    assert n[0] == 50


@pytest.mark.parametrize(
    "url_path,url_query",
    [
        ("/", ""),
        ("/x", ""),
        ("/produits/chaussures-running", "size=42"),
        ("/blog/article", "utm_source=google&utm_medium=cpc"),
        ("/api/v1/items", "id=12345&filter=active"),
    ],
)
def test_hash_handles_various_inputs(url_path: str, url_query: str) -> None:
    h = url_full_hash(url_path, url_query)
    assert isinstance(h, uuid.UUID)
