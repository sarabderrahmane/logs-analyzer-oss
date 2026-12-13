"""T-B-48 — unit tests pour la heuristique url_param_patterns.

On teste la logique pure (entropie session-id, dedup keys, fingerprint
trié) en injectant un session DuckDB minimal.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from logs_analyzer import aggregator
from logs_analyzer.schema import LogHit
from logs_analyzer.storage import insert_hits


@pytest.fixture()
def populated_session(tmp_data_dir: Path, session_factory) -> str:
    """Session avec hits avec query strings variés."""
    from datetime import UTC, datetime

    sid = session_factory()
    base_ts = datetime(2026, 4, 15, 12, 0, tzinfo=UTC)
    hits = [
        LogHit(
            ts=base_ts,
            url_path="/p",
            url_query="page=1&category=shoes",
            status=200,
            client_ip="127.0.0.1",
        ),
        LogHit(
            ts=base_ts,
            url_path="/p",
            url_query="page=2&category=shoes",
            status=200,
            client_ip="127.0.0.1",
        ),
        LogHit(
            ts=base_ts,
            url_path="/x",
            url_query="sid=ABC123def456GHI789jkl",
            status=200,
            client_ip="127.0.0.1",
        ),
    ] * 3  # 3 occ each
    insert_hits(sid, hits)
    return sid


def test_url_param_patterns_groups_by_fingerprint(populated_session: str) -> None:
    rows = aggregator.url_param_patterns(populated_session, min_occurrences=1)
    fps = {r["fingerprint"]: r for r in rows}
    # 2 fingerprints attendus
    assert "category,page" in fps
    assert "sid" in fps


def test_url_param_patterns_detects_session_id(populated_session: str) -> None:
    rows = aggregator.url_param_patterns(populated_session, min_occurrences=1)
    fps = {r["fingerprint"]: r for r in rows}
    assert fps["sid"]["looks_like_session"] is True
    assert fps["category,page"]["looks_like_session"] is False


def test_url_param_patterns_min_occurrences_filter(populated_session: str) -> None:
    rows = aggregator.url_param_patterns(populated_session, min_occurrences=999)
    assert rows == []
