from __future__ import annotations

import socket

import pytest

from logs_analyzer.services import webhooks
from logs_analyzer.services.url_safety import is_url_blocked


def test_blocks_private_ip_literals() -> None:
    assert is_url_blocked("http://127.0.0.1/admin")
    assert is_url_blocked("http://10.0.0.5/")
    assert is_url_blocked("http://169.254.169.254/latest/meta-data")
    assert is_url_blocked("http://[::1]/")


def test_blocks_non_http_schemes() -> None:
    assert is_url_blocked("file:///etc/passwd")
    assert is_url_blocked("ftp://example.com/sitemap.xml")


def test_blocks_hostname_that_resolves_to_private_ip(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_getaddrinfo(
        _host: str,
        port: int | None,
        *_args: object,
        **_kwargs: object,
    ) -> list[tuple[int, int, int, str, tuple[str, int | None]]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.10", port))]

    monkeypatch.setattr("logs_analyzer.services.url_safety.socket.getaddrinfo", fake_getaddrinfo)

    assert is_url_blocked("https://internal.example.test/hook")


def test_allows_hostname_that_resolves_to_public_ip(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_getaddrinfo(
        _host: str,
        port: int | None,
        *_args: object,
        **_kwargs: object,
    ) -> list[tuple[int, int, int, str, tuple[str, int | None]]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr("logs_analyzer.services.url_safety.socket.getaddrinfo", fake_getaddrinfo)

    assert not is_url_blocked("https://example.com/hook")


def test_dns_errors_fail_closed_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_getaddrinfo(
        _host: str,
        _port: int | None,
        *_args: object,
        **_kwargs: object,
    ) -> list[tuple[int, int, int, str, tuple[str, int | None]]]:
        raise OSError("DNS unavailable")

    monkeypatch.setattr("logs_analyzer.services.url_safety.socket.getaddrinfo", fake_getaddrinfo)

    assert is_url_blocked("https://example.com/hook")
    assert not is_url_blocked("https://example.com/hook", fail_closed=False)


def test_webhooks_use_shared_url_guard() -> None:
    assert webhooks.is_url_blocked("http://127.0.0.1/hook")
