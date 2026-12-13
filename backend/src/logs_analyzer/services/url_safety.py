"""Shared URL safety checks for outbound HTTP fetches."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse


class UrlSafetyError(ValueError):
    """Raised when an outbound URL is considered unsafe."""


_BLOCKED_NETWORKS = tuple(
    ipaddress.ip_network(network)
    for network in (
        "0.0.0.0/8",
        "10.0.0.0/8",
        "100.64.0.0/10",
        "127.0.0.0/8",
        "169.254.0.0/16",
        "172.16.0.0/12",
        "192.0.0.0/24",
        "192.168.0.0/16",
        "198.18.0.0/15",
        "224.0.0.0/4",
        "240.0.0.0/4",
        "::/128",
        "::1/128",
        "fc00::/7",
        "fe80::/10",
        "ff00::/8",
    )
)


def _normalize_ip(raw_ip: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        ip = ipaddress.ip_address(raw_ip)
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return any(ip in network for network in _BLOCKED_NETWORKS)


def is_url_blocked(url: str, *, fail_closed: bool = True) -> bool:
    """Return True when ``url`` targets a local/private/reserved network."""

    try:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            return True
        host = parsed.hostname
        if not host:
            return True

        literal_ip = _normalize_ip(host)
        if literal_ip is not None:
            return _is_blocked_ip(literal_ip)

        try:
            infos = socket.getaddrinfo(host, parsed.port)
        except OSError:
            return fail_closed

        for info in infos:
            sockaddr = info[4]
            raw_ip = sockaddr[0] if isinstance(sockaddr, tuple) else None
            if not raw_ip:
                continue
            resolved_ip = _normalize_ip(str(raw_ip))
            if resolved_ip is not None and _is_blocked_ip(resolved_ip):
                return True
        return False
    except Exception:
        return True


def assert_url_allowed(url: str, *, fail_closed: bool = True) -> None:
    if is_url_blocked(url, fail_closed=fail_closed):
        raise UrlSafetyError(f"url refused by SSRF guard: {url}")
