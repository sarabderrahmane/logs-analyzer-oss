"""T-B-27 — tests unitaires sitemap_service + robots_parser."""

from __future__ import annotations

import gzip
import socket

import httpx
import pytest

from logs_analyzer.services.robots_parser import extract_sitemap_urls, parse_robots
from logs_analyzer.services.sitemap_service import (
    SitemapError,
    fetch_sitemap,
    parse_sitemap_bytes,
    parse_sitemap_xml,
)


@pytest.fixture(autouse=True)
def _public_dns_for_mocked_hosts(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_getaddrinfo(
        host: str,
        port: int | None,
        *_args: object,
        **_kwargs: object,
    ) -> list[tuple[int, int, int, str, tuple[str, int | None]]]:
        if host in {"example.com", "x"}:
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
        raise OSError("DNS disabled in sitemap unit tests")

    monkeypatch.setattr(
        "logs_analyzer.services.url_safety.socket.getaddrinfo",
        fake_getaddrinfo,
    )


# ---------------------------------------------------------------------------
# robots_parser
# ---------------------------------------------------------------------------


def test_extract_sitemap_urls_simple() -> None:
    content = """
    User-agent: *
    Disallow: /admin/

    Sitemap: https://example.com/sitemap.xml
    Sitemap: https://example.com/sitemap-news.xml
    """
    assert extract_sitemap_urls(content) == [
        "https://example.com/sitemap.xml",
        "https://example.com/sitemap-news.xml",
    ]


def test_parse_robots_groups() -> None:
    content = """
    User-agent: GPTBot
    User-agent: ClaudeBot
    Disallow: /private/
    Allow: /private/public/

    User-agent: *
    Disallow: /admin/
    """
    parsed = parse_robots(content)
    assert parsed.sitemaps == []
    assert len(parsed.groups) == 2
    g1 = parsed.groups[0]
    assert g1.user_agents == ["GPTBot", "ClaudeBot"]
    assert g1.disallow == ["/private/"]
    assert g1.allow == ["/private/public/"]


def test_parse_robots_tolerates_comments_and_bom() -> None:
    content = "﻿# header\nSitemap: https://x/sitemap.xml # main\n"
    parsed = parse_robots(content)
    assert parsed.sitemaps == ["https://x/sitemap.xml"]


# ---------------------------------------------------------------------------
# parse_sitemap_xml
# ---------------------------------------------------------------------------


_URLSET_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>https://example.com/a</loc>
    <lastmod>2026-04-01</lastmod>
    <changefreq>daily</changefreq>
    <priority>0.8</priority>
  </url>
  <url><loc>https://example.com/b</loc></url>
</urlset>
"""


_INDEX_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap><loc>https://example.com/sitemap-1.xml</loc></sitemap>
  <sitemap><loc>https://example.com/sitemap-2.xml</loc></sitemap>
</sitemapindex>
"""


def test_parse_sitemap_xml_urlset() -> None:
    urls, children = parse_sitemap_xml(_URLSET_XML, "https://example.com/sitemap.xml")
    assert children == []
    assert len(urls) == 2
    assert urls[0].loc == "https://example.com/a"
    assert urls[0].lastmod == "2026-04-01"
    assert urls[0].changefreq == "daily"
    assert urls[0].priority == 0.8
    assert urls[1].loc == "https://example.com/b"
    assert urls[1].priority is None


def test_parse_sitemap_xml_index() -> None:
    urls, children = parse_sitemap_xml(_INDEX_XML, "https://example.com/sitemap.xml")
    assert urls == []
    assert children == [
        "https://example.com/sitemap-1.xml",
        "https://example.com/sitemap-2.xml",
    ]


def test_parse_sitemap_xml_malformed_raises() -> None:
    with pytest.raises(SitemapError) as exc:
        parse_sitemap_xml(b"<not-xml", "https://x")
    assert exc.value.reason == "malformed_xml"


def test_parse_sitemap_bytes_gzip() -> None:
    data = gzip.compress(_URLSET_XML)
    res = parse_sitemap_bytes(data, source_url="https://x/sitemap.xml.gz")
    assert len(res.urls) == 2
    assert res.errors == []


# ---------------------------------------------------------------------------
# fetch_sitemap (httpx mocké)
# ---------------------------------------------------------------------------


def _mock_transport(routes: dict[str, tuple[int, bytes, dict[str, str] | None]]):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url not in routes:
            return httpx.Response(404)
        status, body, headers = routes[url]
        return httpx.Response(status, content=body, headers=headers or {})

    return httpx.MockTransport(handler)


@pytest.mark.asyncio
async def test_fetch_sitemap_simple() -> None:
    routes = {
        "https://example.com/sitemap.xml": (200, _URLSET_XML, {"content-type": "application/xml"}),
    }
    async with httpx.AsyncClient(transport=_mock_transport(routes)) as client:
        res = await fetch_sitemap("https://example.com/sitemap.xml", client=client)
    assert len(res.urls) == 2
    assert res.errors == []
    assert "https://example.com/sitemap.xml" in res.fetched_sitemaps


@pytest.mark.asyncio
async def test_fetch_sitemap_index_recursive() -> None:
    child_a = b"""<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
        <url><loc>https://x/a1</loc></url><url><loc>https://x/a2</loc></url></urlset>"""
    child_b = b"""<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
        <url><loc>https://x/b1</loc></url></urlset>"""
    routes = {
        "https://x/sitemap.xml": (200, _INDEX_XML.replace(b"example.com", b"x"), None),
        "https://x/sitemap-1.xml": (200, child_a, None),
        "https://x/sitemap-2.xml": (200, child_b, None),
    }
    async with httpx.AsyncClient(transport=_mock_transport(routes)) as client:
        res = await fetch_sitemap("https://x/sitemap.xml", client=client)
    locs = {u.loc for u in res.urls}
    assert locs == {"https://x/a1", "https://x/a2", "https://x/b1"}
    assert len(res.fetched_sitemaps) == 3


@pytest.mark.asyncio
async def test_fetch_sitemap_robots_then_sitemap() -> None:
    robots = b"User-agent: *\nDisallow:\nSitemap: https://example.com/sitemap.xml\n"
    routes = {
        "https://example.com/robots.txt": (200, robots, {"content-type": "text/plain"}),
        "https://example.com/sitemap.xml": (200, _URLSET_XML, None),
    }
    async with httpx.AsyncClient(transport=_mock_transport(routes)) as client:
        res = await fetch_sitemap("https://example.com/robots.txt", client=client)
    assert len(res.urls) == 2


@pytest.mark.asyncio
async def test_fetch_sitemap_gzip() -> None:
    routes = {
        "https://x/s.xml.gz": (
            200,
            gzip.compress(_URLSET_XML),
            {"content-type": "application/x-gzip"},
        ),
    }
    async with httpx.AsyncClient(transport=_mock_transport(routes)) as client:
        res = await fetch_sitemap("https://x/s.xml.gz", client=client)
    assert len(res.urls) == 2
    assert res.errors == []


@pytest.mark.asyncio
async def test_fetch_sitemap_http_error_collected() -> None:
    routes = {
        "https://x/sitemap.xml": (500, b"oops", None),
    }
    async with httpx.AsyncClient(transport=_mock_transport(routes)) as client:
        res = await fetch_sitemap("https://x/sitemap.xml", client=client)
    assert res.urls == []
    assert len(res.errors) == 1
    assert res.errors[0].reason == "http_error"


@pytest.mark.asyncio
async def test_fetch_sitemap_malformed_xml_collected() -> None:
    routes = {
        "https://x/sitemap.xml": (200, b"<not-xml", None),
    }
    async with httpx.AsyncClient(transport=_mock_transport(routes)) as client:
        res = await fetch_sitemap("https://x/sitemap.xml", client=client)
    assert res.urls == []
    assert len(res.errors) == 1
    assert res.errors[0].reason == "malformed_xml"


@pytest.mark.asyncio
async def test_fetch_sitemap_blocks_loopback_url_before_request() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"unsafe URL should not be fetched: {request.url}")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        res = await fetch_sitemap("http://127.0.0.1/sitemap.xml", client=client)

    assert res.urls == []
    assert len(res.errors) == 1
    assert res.errors[0].reason == "ssrf_blocked"


@pytest.mark.asyncio
async def test_fetch_sitemap_blocks_private_redirect_target() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://example.com/sitemap.xml":
            return httpx.Response(
                302,
                headers={"location": "http://169.254.169.254/latest/meta-data"},
            )
        raise AssertionError(f"unsafe redirect target should not be fetched: {request.url}")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        res = await fetch_sitemap("https://example.com/sitemap.xml", client=client)

    assert res.urls == []
    assert len(res.errors) == 1
    assert res.errors[0].reason == "ssrf_blocked"


@pytest.mark.asyncio
async def test_fetch_sitemap_rejects_non_http_scheme() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"unsafe URL should not be fetched: {request.url}")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        res = await fetch_sitemap("file:///etc/passwd", client=client)

    assert res.urls == []
    assert len(res.errors) == 1
    assert res.errors[0].reason == "ssrf_blocked"
