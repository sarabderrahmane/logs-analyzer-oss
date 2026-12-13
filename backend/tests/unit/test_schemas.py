"""T-B-16 — Tests unitaires des schémas Pydantic exposés par l'API.

Couvre :
- Construction depuis dict aggregator (round-trip, valeurs limites)
- Validation des contraintes (status enum, ge/le)
- Sérialisation JSON propre (compatible openapi-typescript)
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from logs_analyzer.schemas import (
    BotFamilyStat,
    CrawlFrequencyDistribution,
    ErrorResponse,
    HitsByTemplateRow,
    IngestJobRead,
    MobileFirstRatio,
    OrphanRow,
    SessionCreate,
    SessionDeleted,
    SessionRead,
    StaleRow,
    StatsSummary,
    StatusCodeDistribution,
    TimelinePoint,
    TopUrlRow,
    TtfbByBotRow,
    UploadAccepted,
    WasteBreakdown,
)

# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------


def test_session_read_round_trip() -> None:
    payload = {
        "id": "11111111-2222-3333-4444-555555555555",
        "label": "X",
        "site_url": "https://x.test",
        "status": "processed",
        "created_at": "2026-04-15T10:00:00Z",
        "updated_at": "2026-04-15T10:30:00Z",
        "file_name": "logs.gz",
        "window_start": None,
        "window_end": None,
        "total_hits": 100,
        "googlebot_hits": 30,
        "ai_bot_hits": 5,
        "spoofed_hits": 0,
        "error": None,
    }
    read = SessionRead(**payload)
    assert read.status == "processed"
    assert read.total_hits == 100
    # Round-trip
    again = SessionRead(**read.model_dump())
    assert again == read


def test_session_read_rejects_invalid_status() -> None:
    with pytest.raises(ValidationError):
        SessionRead(
            id="x",
            label="L",
            site_url="https://x",
            status="WRONG",  # type: ignore[arg-type]
            created_at="x",
            updated_at="x",
        )


def test_session_create_min_max_length() -> None:
    SessionCreate(label="L", site_url="https://x")
    with pytest.raises(ValidationError):
        SessionCreate(label="", site_url="https://x")
    with pytest.raises(ValidationError):
        SessionCreate(label="X" * 201, site_url="https://x")


def test_session_deleted_default_status() -> None:
    d = SessionDeleted(session_id="abc")
    assert d.status == "deleted"


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------


def test_ingest_job_read_progress_bounds() -> None:
    base = {
        "id": "j",
        "session_id": "s",
        "kind": "ingest",
        "state": "running",
        "progress_pct": 50.0,
        "hits_processed": 12000,
        "error": None,
        "file_name": "logs.gz",
        "file_path": "stage://x",
        "created_at": "x",
        "updated_at": "x",
    }
    j = IngestJobRead(**base)
    assert j.progress_pct == 50.0

    with pytest.raises(ValidationError):
        IngestJobRead(**{**base, "progress_pct": -1.0})
    with pytest.raises(ValidationError):
        IngestJobRead(**{**base, "progress_pct": 101.0})
    with pytest.raises(ValidationError):
        IngestJobRead(**{**base, "hits_processed": -1})


def test_ingest_job_read_state_literal() -> None:
    base = {
        "id": "j",
        "kind": "ingest",
        "progress_pct": 0.0,
        "hits_processed": 0,
        "created_at": "x",
        "updated_at": "x",
    }
    for st in ("queued", "running", "done", "failed"):
        IngestJobRead(**{**base, "state": st})
    with pytest.raises(ValidationError):
        IngestJobRead(**{**base, "state": "WRONG"})


def test_upload_accepted_size_non_negative() -> None:
    UploadAccepted(
        job_id="j",
        session_id="s",
        file_name="x.gz",
        size_bytes=0,
        poll_url="/api/jobs/j",
        stream_url="/api/jobs/j/stream",
    )
    with pytest.raises(ValidationError):
        UploadAccepted(
            job_id="j",
            session_id="s",
            file_name="x.gz",
            size_bytes=-1,
            poll_url="x",
            stream_url="x",
        )


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------


def test_stats_summary_defaults() -> None:
    s = StatsSummary()
    assert s.total_hits == 0 and s.window_days == 0 and s.window_start is None


def test_bot_family_stat_round_trip() -> None:
    row = {
        "bot_family": "googlebot",
        "hits": 5580,
        "verified": 5580,
        "spoofed": 0,
        "avg_response_ms": 420.5,
    }
    b = BotFamilyStat(**row)
    assert b.avg_response_ms == 420.5
    # null avg toléré
    BotFamilyStat(bot_family="x", hits=1, verified=0, spoofed=0, avg_response_ms=None)


def test_status_code_distribution_root_dict() -> None:
    d = StatusCodeDistribution(root={"200": 10, "301": 2})
    # RootModel : .root expose le dict
    assert d.root["200"] == 10
    # JSON sérialisation = dict direct
    assert d.model_dump() == {"200": 10, "301": 2}


def test_waste_breakdown_defaults_zero() -> None:
    w = WasteBreakdown()
    assert w.total == 0 and w.waste_pct == 0.0


def test_timeline_point_basic() -> None:
    p = TimelinePoint(day="2026-04-15", hits=42)
    assert p.hits == 42


def test_top_url_row_optional_fields() -> None:
    row = TopUrlRow(url_path="/", hits=10, days_crawled=5)
    assert row.template is None and row.indexable is None


def test_orphan_and_stale_rows() -> None:
    OrphanRow(url_path="/", hits=1, first_seen=None, last_seen=None)
    StaleRow(url_path="/", template=None, total_hits=10, last_seen="x", days_since=42)


def test_hits_by_template_row() -> None:
    h = HitsByTemplateRow(template="pdp", hits=100, urls=12, avg_ttfb_ms=350.5)
    assert h.template == "pdp"


def test_ttfb_by_bot_row_optional() -> None:
    TtfbByBotRow(bot_family="googlebot", avg_ms=None, p50_ms=None, p95_ms=None, hits=0)


def test_crawl_frequency_distribution_defaults() -> None:
    f = CrawlFrequencyDistribution()
    assert f.bucket_24_plus == 0


def test_mobile_first_ratio_defaults() -> None:
    m = MobileFirstRatio()
    assert m.mobile_pct == 0.0 and m.total_html_hits == 0


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


def test_error_response_basic() -> None:
    e = ErrorResponse(
        code="session_not_found",
        message="session not found",
        detail={"session_id": "abc"},
        request_id="req-1",
        timestamp="2026-04-30T00:00:00Z",
    )
    assert e.code == "session_not_found"
    assert e.detail == {"session_id": "abc"}


def test_error_response_rejects_unknown_code() -> None:
    with pytest.raises(ValidationError):
        ErrorResponse(
            code="totally_unknown",  # type: ignore[arg-type]
            message="x",
            timestamp="2026-04-30T00:00:00Z",
        )
