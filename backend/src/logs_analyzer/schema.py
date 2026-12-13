"""Schéma de hit log + DDL DuckDB.

`LogHit.ts` exige désormais un `datetime` **timezone-aware** (T-B-05).
Les parsers doivent fournir un timestamp avec tzinfo ou laisser le
dispatcher faire le fallback `default_log_timezone`. Les datetimes
sont stockés en UTC dans DuckDB.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

BotFamily = Literal[
    "googlebot",
    "bingbot",
    "duckduckbot",
    "yandexbot",
    "baiduspider",
    "google_other",  # AdsBot, InspectionTool, etc.
    "google_extended",  # IA training
    "gptbot",
    "oai_searchbot",
    "chatgpt_user",
    "claudebot",
    "claude_user",
    "claude_searchbot",
    "claude_web",
    "perplexitybot",
    "perplexity_user",
    "applebot",
    "applebot_extended",
    "ccbot",
    "meta_externalagent",
    "facebookbot",
    "amazonbot",
    "bytespider",
    "mistralai",
    "duckassistbot",
    "ahrefsbot",
    "semrushbot",
    "mj12bot",
    "human",
    "unknown",
]


class LogHit(BaseModel):
    """Représentation canonique d'un hit log, indépendante du format source."""

    model_config = ConfigDict(extra="ignore")

    ts: datetime
    method: str = "GET"
    url_path: str
    url_query: str = ""
    status: int
    bytes_sent: int = 0
    response_time_ms: int = 0
    client_ip: str = ""
    user_agent: str = ""
    referer: str = ""

    # Enrichi en pipeline post-parsing.
    # ``bot_verification`` est l'état tri-valué de référence (audit P1) :
    # verified | spoofed | inconclusive | not_applicable, accompagné du
    # code raison, de la source (ip_range/fcrdns/none) et de la date du
    # check. Les booléens ``bot_verified``/``bot_spoofed`` sont des vues
    # dérivées conservées pour les agrégations existantes — un hit
    # ``inconclusive`` a les deux à False.
    bot_family: str = "unknown"
    bot_subtype: str = ""
    bot_verified: bool = False
    bot_spoofed: bool = False
    bot_verification: str = "not_applicable"
    bot_verification_reason: str = ""
    bot_verification_source: str = "none"
    bot_verified_at: datetime | None = None

    # T-B-54 — vhost / Host header. None pour les formats sans virtualhost
    # (toutes les sessions pre-T-B-54 sont dans ce cas et restent legales).
    host: str | None = None

    @field_validator("ts")
    @classmethod
    def _ts_must_be_aware(cls, v: datetime) -> datetime:
        """Le timestamp doit porter une tzinfo. Toute ingestion en UTC."""
        if v.tzinfo is None:
            raise ValueError(
                "LogHit.ts must be timezone-aware. Parsers must produce "
                "an aware datetime; the dispatcher applies "
                "Settings.default_log_timezone as fallback."
            )
        return v


# ============================================================================
# DuckDB DDL
# ============================================================================


CREATE_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS log_hits (
    ts                  TIMESTAMP NOT NULL,
    date                DATE NOT NULL,
    hour                UTINYINT NOT NULL,

    method              VARCHAR,
    url_path            VARCHAR NOT NULL,
    url_query           VARCHAR,
    url_full_hash       UUID NOT NULL,

    status              USMALLINT NOT NULL,
    bytes_sent          UINTEGER,
    response_time_ms    UINTEGER,

    client_ip           VARCHAR,
    user_agent          VARCHAR,
    referer             VARCHAR,

    bot_family          VARCHAR NOT NULL,
    bot_subtype         VARCHAR,
    bot_verified        BOOLEAN NOT NULL,
    bot_spoofed         BOOLEAN NOT NULL,

    page_template       VARCHAR,
    page_indexable      BOOLEAN,
    page_canonical_self BOOLEAN,
    page_depth          UTINYINT,

    host                VARCHAR,

    -- Phase 3.1 (migration 0011) — en fin de table pour refléter l'ordre
    -- réel des DBs migrées (ALTER TABLE ADD COLUMN ajoute à la fin).
    bot_verification    VARCHAR DEFAULT 'not_applicable',
    bot_verification_reason VARCHAR,
    bot_verification_source VARCHAR,
    bot_verified_at     TIMESTAMP
);
"""

CREATE_INDEXES_DDL = [
    "CREATE INDEX IF NOT EXISTS idx_hits_bot ON log_hits(bot_family, ts);",
    "CREATE INDEX IF NOT EXISTS idx_hits_url ON log_hits(url_full_hash, ts);",
    "CREATE INDEX IF NOT EXISTS idx_hits_status ON log_hits(status, ts);",
    "CREATE INDEX IF NOT EXISTS idx_hits_template ON log_hits(page_template, ts);",
    "CREATE INDEX IF NOT EXISTS idx_hits_host ON log_hits(host, ts);",
]
