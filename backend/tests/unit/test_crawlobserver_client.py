"""Unit tests pour le client API CrawlObserver (Phase C)."""

from __future__ import annotations

import gzip
import json
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from logs_analyzer.services.crawlobserver_client import (
    CrawlObserverClient,
    CrawlObserverClientError,
)


def _mock_transport(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.MockTransport:
    return httpx.MockTransport(handler)


def _make_client(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    api_key: str | None = None,
    basic_user: str | None = None,
    basic_password: str | None = None,
) -> CrawlObserverClient:
    return CrawlObserverClient(
        base_url="http://co.test/api",
        api_key=api_key,
        basic_user=basic_user,
        basic_password=basic_password,
        transport=_mock_transport(handler),
    )


@pytest.mark.asyncio
async def test_health_returns_status_ok(tmp_data_dir) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/api/health"
        return httpx.Response(200, json={"status": "ok"})

    client = _make_client(handler)
    res = await client.health()
    assert res == {"status": "ok"}


@pytest.mark.asyncio
async def test_health_unreachable_raises(tmp_data_dir) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    client = _make_client(handler)
    with pytest.raises(CrawlObserverClientError) as exc:
        await client.health()
    assert "unreachable" in str(exc.value)


@pytest.mark.asyncio
async def test_api_key_sets_authorization_header(tmp_data_dir) -> None:
    captured: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        captured.append(req.headers.get("authorization", ""))
        return httpx.Response(200, json={"status": "ok"})

    client = _make_client(handler, api_key="abc-123")
    await client.health()
    assert captured == ["Bearer abc-123"]


@pytest.mark.asyncio
async def test_basic_auth_sets_credentials(tmp_data_dir) -> None:
    captured: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        captured.append(req.headers.get("authorization", ""))
        return httpx.Response(200, json={"status": "ok"})

    client = _make_client(handler, basic_user="u", basic_password="p")
    await client.health()
    assert captured and captured[0].startswith("Basic ")


@pytest.mark.asyncio
async def test_list_sessions_paginated_response(tmp_data_dir) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/api/sessions"
        assert req.url.params.get("limit") == "10"
        return httpx.Response(
            200,
            json={
                "sessions": [
                    {
                        "ID": "s1",
                        "Status": "completed",
                        "PagesCrawled": 100,
                        "SeedURLs": ["https://x.com"],
                        "is_running": False,
                    }
                ],
                "total": 42,
            },
        )

    client = _make_client(handler)
    items, total = await client.list_sessions(limit=10)
    assert total == 42
    assert len(items) == 1
    assert items[0].id == "s1"
    assert items[0].pages_crawled == 100


@pytest.mark.asyncio
async def test_list_sessions_legacy_array_response(tmp_data_dir) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[
                {"ID": "s2", "Status": "running", "PagesCrawled": 5},
            ],
        )

    client = _make_client(handler)
    items, total = await client.list_sessions(limit=0)
    assert total == 1
    assert items[0].id == "s2"
    assert items[0].status == "running"


@pytest.mark.asyncio
async def test_list_sessions_401_raises(tmp_data_dir) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "unauthorized"})

    client = _make_client(handler)
    with pytest.raises(CrawlObserverClientError) as exc:
        await client.list_sessions()
    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_start_crawl_requires_seeds(tmp_data_dir) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(201, json={"session_id": "abc", "status": "started"})

    client = _make_client(handler)
    with pytest.raises(CrawlObserverClientError):
        await client.start_crawl({})


@pytest.mark.asyncio
async def test_start_crawl_returns_session_id(tmp_data_dir) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        assert body["seeds"] == ["https://x.com"]
        return httpx.Response(201, json={"session_id": "xyz", "status": "queued"})

    client = _make_client(handler)
    res = await client.start_crawl({"seeds": ["https://x.com"]})
    assert res == {"session_id": "xyz", "status": "queued"}


@pytest.mark.asyncio
async def test_download_export_streams_to_file(tmp_data_dir, tmp_path: Path) -> None:
    payload = b'{"t":"meta","v":1,"session":{"id":"s1"}}\n{"t":"page","d":{"url":"https://x"}}\n'
    gz_payload = gzip.compress(payload)

    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/api/sessions/s1/export"
        return httpx.Response(
            200,
            content=gz_payload,
            headers={"content-type": "application/gzip"},
        )

    client = _make_client(handler)
    target = tmp_path / "co.jsonl.gz"
    n = await client.download_export("s1", target)
    assert n == len(gz_payload)
    assert target.read_bytes() == gz_payload


@pytest.mark.asyncio
async def test_download_export_404_raises(tmp_data_dir, tmp_path: Path) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": "session not found"})

    client = _make_client(handler)
    with pytest.raises(CrawlObserverClientError) as exc:
        await client.download_export("nope", tmp_path / "x.jsonl.gz")
    assert exc.value.status_code == 404
    assert not (tmp_path / "x.jsonl.gz").exists()


@pytest.mark.asyncio
async def test_session_stats_propagates_payload(tmp_data_dir) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/api/sessions/abc/stats"
        return httpx.Response(200, json={"pages": 100, "links": 5000})

    client = _make_client(handler)
    res = await client.session_stats("abc")
    assert res == {"pages": 100, "links": 5000}
