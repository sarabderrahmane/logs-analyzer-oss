"""Parser Apache combined / Nginx default log format.

Format type :
    %h %l %u %t \"%r\" %>s %b \"%{Referer}i\" \"%{User-Agent}i\"

Ex :
    66.249.66.1 - - [27/Apr/2026:12:34:56 +0000] "GET /product/123 HTTP/1.1" 200 5234 "-" "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"

Variants supportés :
- Sans response time
- Avec response time (`%D` Apache en µs, `$request_time` Nginx en s, `%T` en s)
  — unité configurée ou détectée déterministiquement, cf. ``_response_time_ms``.
- Avec virtualhost prefix
- Timezone offsets (T-B-05) : `+0200`, `-0500`, etc. → conversion UTC.
- Sans timezone : fallback `default_log_timezone` injecté par le dispatcher
  (offset fixe ou zone IANA — DST géré par zoneinfo).
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from urllib.parse import urlparse

import structlog

from logs_analyzer.schema import LogHit

log = structlog.get_logger()

# Format de date Apache : 27/Apr/2026:12:34:56 +0000
_APACHE_TS_RE = re.compile(r"\[(\d{2})/(\w{3})/(\d{4}):(\d{2}):(\d{2}):(\d{2})\s*([+-]\d{4})?\]")
_MONTH = {
    "Jan": 1,
    "Feb": 2,
    "Mar": 3,
    "Apr": 4,
    "May": 5,
    "Jun": 6,
    "Jul": 7,
    "Aug": 8,
    "Sep": 9,
    "Oct": 10,
    "Nov": 11,
    "Dec": 12,
}

# Regex principale combinée — gère espaces dans quoted strings
_LINE_RE = re.compile(
    r"""^
    (?:(?P<vhost>\S+)\s+)?            # vhost optionnel
    (?P<remote>\S+)\s+                # remote IP
    (?P<ident>\S+)\s+                 # remote logname (souvent -)
    (?P<user>\S+)\s+                  # remote user (souvent -)
    \[(?P<time>[^\]]+)\]\s+           # date+heure
    "(?P<request>(?:[^"\\]|\\.)*)"\s+ # "GET /url HTTP/1.1"
    (?P<status>\d{3})\s+              # status
    (?P<bytes>\S+)\s+                 # bytes (peut être "-")
    "(?P<referer>(?:[^"\\]|\\.)*)"\s+ # referer
    "(?P<ua>(?:[^"\\]|\\.)*)"         # user-agent
    (?:\s+(?P<rest>.*))?              # optionnel : %D ou X-Forwarded-For
    \s*$
    """,
    re.VERBOSE,
)


def sniff_apache_combined(line: str) -> bool:
    """Détecte si une ligne est plausiblement un format Apache combined."""
    return bool(_LINE_RE.match(line))


def _parse_tz_offset(raw: str | None) -> timezone | None:
    """Convertit `+0200` / `-0500` → ``timezone``. Retourne None si absent ou invalide."""
    if not raw:
        return None
    if len(raw) != 5 or raw[0] not in ("+", "-") or not raw[1:].isdigit():
        return None
    sign = 1 if raw[0] == "+" else -1
    hours = int(raw[1:3])
    minutes = int(raw[3:5])
    if hours > 23 or minutes > 59:
        return None
    offset = timedelta(hours=hours, minutes=minutes)
    return timezone(sign * offset)


def _parse_apache_ts(s: str, *, default_tz: tzinfo = UTC) -> datetime | None:
    """Parse une date Apache. Retourne un datetime **aware** UTC.

    - `default_tz` est utilisé quand le log n'expose pas d'offset.
    """
    m = _APACHE_TS_RE.match(s if s.startswith("[") else f"[{s}]")
    if not m:
        return None
    day, mon, year, h, mi, sec, raw_tz = m.groups()
    tz = _parse_tz_offset(raw_tz) if raw_tz else default_tz
    if tz is None:
        # offset présent mais malformé → on rejette
        return None
    try:
        local_dt = datetime(
            int(year),
            _MONTH[mon],
            int(day),
            int(h),
            int(mi),
            int(sec),
            tzinfo=tz,
        )
    except (KeyError, ValueError):
        return None
    return local_dt.astimezone(UTC)


def _response_time_ms(raw: str, unit: str) -> int:
    """Convertit le token temps de réponse en millisecondes.

    ``unit`` :
    - ``"s"`` / ``"ms"`` / ``"us"`` : unité imposée par la configuration.
    - ``"auto"`` : détection déterministe basée sur la *forme* du token, pas
      sur sa magnitude — Nginx ``$request_time`` est toujours formaté avec
      décimales (``0.005``), Apache ``%D`` est toujours un entier de
      microsecondes. L'ancienne heuristique ``v <= 1000 → secondes``
      transformait un ``%D=500`` (0,5 ms) en 500 000 ms (audit P1 — TTFB).
    """
    try:
        v = float(raw)
    except ValueError:
        return 0
    if unit == "auto":
        unit = "s" if ("." in raw or "e" in raw.lower()) else "us"
    if unit == "s":
        ms = v * 1000.0
    elif unit == "ms":
        ms = v
    else:  # "us"
        ms = v / 1000.0
    return max(0, int(ms))


def parse_apache_combined(
    line: str,
    *,
    default_tz: tzinfo = UTC,
    response_time_unit: str = "auto",
) -> LogHit | None:
    """Parse une ligne Apache combined → LogHit ou None si ligne corrompue."""
    m = _LINE_RE.match(line)
    if not m:
        return None
    g = m.groupdict()

    ts = _parse_apache_ts(g["time"], default_tz=default_tz)
    if ts is None:
        return None

    request = g["request"]
    parts = request.split(" ", 2)
    method = parts[0] if parts else "GET"
    raw_url = parts[1] if len(parts) > 1 else "/"
    parsed = urlparse(raw_url)
    url_path = parsed.path or "/"
    url_query = parsed.query or ""

    try:
        status = int(g["status"])
    except ValueError:
        return None

    try:
        bytes_sent = int(g["bytes"])
    except ValueError:
        bytes_sent = 0  # "-" ou autre

    response_time_ms = 0
    rest = g.get("rest") or ""
    rest_parts = rest.split()
    if rest_parts:
        response_time_ms = _response_time_ms(rest_parts[0], response_time_unit)

    # T-B-54 — propage le vhost si présent. La regex le rend optionnel, donc
    # ``g["vhost"]`` est ``None`` sur les lignes sans préfixe vhost (= ancien
    # comportement). ``"-"`` est parfois utilisé en placeholder Apache —
    # on le traite comme absent pour éviter une colonne pleine de tirets.
    raw_vhost = g.get("vhost")
    host = raw_vhost if raw_vhost and raw_vhost != "-" else None

    return LogHit(
        ts=ts,
        method=method,
        url_path=url_path,
        url_query=url_query,
        status=status,
        bytes_sent=bytes_sent,
        response_time_ms=response_time_ms,
        client_ip=g["remote"],
        user_agent=g["ua"],
        referer=g["referer"] if g["referer"] != "-" else "",
        host=host,
    )
