"""Parser JSON line — format moderne (Caddy, K8s ingress, custom).

Format = un objet JSON par ligne. Champs courants normalisés :
    timestamp / time / @timestamp / ts
    method / request_method
    url / path / uri / request_uri
    status / response_code / status_code
    bytes_sent / size / response_size
    request_time / response_time / duration_ms
    remote_addr / client_ip / ip
    user_agent / http_user_agent / useragent
    referer / http_referer / referrer

Couvre aussi Cloudflare Logpush (champs PascalCase : ClientIP,
ClientRequestUserAgent, EdgeStartTimestamp, etc.).

T-B-05 : tout timestamp est rendu **timezone-aware**. Si la chaîne
est naïve (pas de Z ni d'offset), on applique ``default_tz``
(UTC par défaut, paramétrable via le dispatcher).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, tzinfo
from typing import Any
from urllib.parse import urlparse

from logs_analyzer.schema import LogHit


def sniff_json_line(line: str) -> bool:
    s = line.strip()
    if not s.startswith("{") or not s.endswith("}"):
        return False
    try:
        json.loads(s)
        return True
    except (json.JSONDecodeError, ValueError):
        return False


def _first(obj: dict[str, Any], *keys: str, default: Any = None) -> Any:
    for k in keys:
        if k in obj:
            return obj[k]
        # Insensible à la casse pour formats Pascal/snake mixés
        for actual in obj:
            if actual.lower() == k.lower():
                return obj[actual]
    return default


def _ensure_aware(dt: datetime, default_tz: tzinfo) -> datetime:
    """Force la tzinfo. Si naïf, applique default_tz (généralement UTC)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=default_tz).astimezone(UTC)
    return dt.astimezone(UTC)


def _parse_ts(value: Any, *, default_tz: tzinfo = UTC) -> datetime | None:
    """Parse un timestamp en datetime aware UTC. None si invalide."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        # Probablement epoch — distinguer ms vs ns vs s
        try:
            v = float(value)
            if v > 1e15:  # ns
                v /= 1e9
            elif v > 1e12:  # ms
                v /= 1e3
            return datetime.fromtimestamp(v, UTC)
        except (ValueError, OSError):
            return None
    s = str(value).strip()
    # ISO 8601 + Z
    try:
        parsed = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return _ensure_aware(parsed, default_tz)
    except ValueError:
        pass
    # RFC 3339 / nanosec Cloudflare (2026-04-27T12:34:56.123456789Z)
    if "." in s and (s.endswith("Z") or "+" in s):
        try:
            base, frac = s.split(".", 1)
            tz_part = ""
            if "+" in frac:
                frac, tz_part = frac.split("+", 1)
                tz_part = "+" + tz_part
            elif "Z" in frac:
                frac = frac.replace("Z", "")
                tz_part = "+00:00"
            frac = frac[:6]  # micro précision max
            parsed = datetime.fromisoformat(f"{base}.{frac}{tz_part}")
            return _ensure_aware(parsed, default_tz)
        except ValueError:
            pass
    return None


def parse_json_line(line: str, *, default_tz: tzinfo = UTC) -> LogHit | None:
    s = line.strip()
    if not s:
        return None
    try:
        obj = json.loads(s)
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(obj, dict):
        return None

    ts = _parse_ts(
        _first(
            obj,
            "EdgeStartTimestamp",
            "@timestamp",
            "timestamp",
            "time",
            "ts",
            "datetime",
            "date",
        ),
        default_tz=default_tz,
    )
    if ts is None:
        return None

    method = str(
        _first(obj, "ClientRequestMethod", "method", "request_method", default="GET")
    ).upper()

    raw_uri = str(
        _first(
            obj,
            "ClientRequestURI",
            "url",
            "uri",
            "path",
            "request_uri",
            "request",
            default="/",
        )
    )
    parsed = urlparse(raw_uri)
    url_path = parsed.path or raw_uri or "/"
    url_query = parsed.query or ""

    status_raw = _first(
        obj, "EdgeResponseStatus", "OriginResponseStatus", "status", "response_code"
    )
    try:
        status = int(status_raw) if status_raw is not None else 0
    except (TypeError, ValueError):
        return None

    bytes_raw = _first(
        obj,
        "EdgeResponseBytes",
        "bytes_sent",
        "bytes",
        "size",
        "response_size",
        "body_bytes_sent",
        default=0,
    )
    try:
        bytes_sent = int(bytes_raw) if bytes_raw is not None else 0
    except (TypeError, ValueError):
        bytes_sent = 0

    # Cloudflare est en nanosecondes ; Nginx en secondes ; autres en ms.
    # On utilise le nom de champ pour être déterministe.
    if "OriginResponseTime" in obj:
        rt_raw = obj["OriginResponseTime"]
        scale_to_ms: float | None = 1e-6  # ns → ms
    elif "EdgeTimeToFirstByteMs" in obj:
        rt_raw = obj["EdgeTimeToFirstByteMs"]
        scale_to_ms = 1.0  # déjà en ms
    else:
        rt_raw = _first(
            obj,
            "response_time_ms",
            "duration_ms",
            "response_time",
            "request_time",
            "duration",
            default=0,
        )
        # `*_ms` est explicitement en ms ; les autres champs partent en heuristique
        scale_to_ms = 1.0 if any(k in obj for k in ("response_time_ms", "duration_ms")) else None
    try:
        rt = float(rt_raw or 0)
        if scale_to_ms is not None:
            response_time_ms = max(0, int(rt * scale_to_ms))
        elif rt < 100:  # secondes Nginx
            response_time_ms = int(rt * 1000)
        else:
            response_time_ms = int(rt)
    except (TypeError, ValueError):
        response_time_ms = 0

    client_ip = str(_first(obj, "ClientIP", "remote_addr", "client_ip", "ip", default=""))
    user_agent = str(
        _first(
            obj,
            "ClientRequestUserAgent",
            "user_agent",
            "http_user_agent",
            "useragent",
            "ua",
            default="",
        )
    )
    referer = str(
        _first(
            obj,
            "ClientRequestReferer",
            "referer",
            "http_referer",
            "referrer",
            default="",
        )
    )

    # T-B-54 — vhost / Host header. ``ClientRequestHost`` est l'idiome
    # Cloudflare Logpush, ``host`` / ``server_name`` les variantes Nginx
    # / K8s ingress. None si aucun n'est présent.
    raw_host = _first(
        obj,
        "ClientRequestHost",
        "host",
        "Host",
        "server_name",
        "vhost",
        default=None,
    )
    host = str(raw_host) if raw_host else None
    if host == "-":
        host = None

    return LogHit(
        ts=ts,
        method=method,
        url_path=url_path,
        url_query=url_query,
        status=status,
        bytes_sent=bytes_sent,
        response_time_ms=response_time_ms,
        client_ip=client_ip,
        user_agent=user_agent,
        referer=referer if referer != "-" else "",
        host=host,
    )
