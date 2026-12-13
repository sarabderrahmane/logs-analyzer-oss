"""Parsers multi-format pour logs serveur.

Auto-détection par sniffing première ligne. Format canonique de sortie :
``LogHit`` (cf. schema.py).
"""

from logs_analyzer.parsers.apache_combined import (
    parse_apache_combined,
    sniff_apache_combined,
)
from logs_analyzer.parsers.dispatcher import (
    LogFormat,
    LogParseError,
    detect_format,
    parse_log_line,
    resolve_timezone,
    stream_parse,
)
from logs_analyzer.parsers.json_lines import (
    parse_json_line,
    sniff_json_line,
)

__all__ = [
    "LogFormat",
    "LogParseError",
    "detect_format",
    "parse_apache_combined",
    "parse_json_line",
    "parse_log_line",
    "resolve_timezone",
    "sniff_apache_combined",
    "sniff_json_line",
    "stream_parse",
]
