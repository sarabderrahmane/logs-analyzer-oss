"""Stockage DuckDB par session — un fichier par session uploadée."""

from __future__ import annotations

import csv
import hashlib
import os
import tempfile
import uuid
from collections.abc import Iterable, Iterator
from contextlib import contextmanager, suppress
from typing import Any

import duckdb
import structlog

from logs_analyzer.config import session_db_path
from logs_analyzer.migrations import apply_session_migrations
from logs_analyzer.schema import LogHit

log = structlog.get_logger()


@contextmanager
def session_db_connection(
    session_id: str, *, read_only: bool = False
) -> Iterator[duckdb.DuckDBPyConnection]:
    path = session_db_path(session_id)
    conn = duckdb.connect(str(path), read_only=read_only)
    try:
        yield conn
    finally:
        conn.close()


def init_db(session_id: str) -> None:
    """Crée / met à jour le schéma DuckDB d'une session.

    Délègue à :func:`apply_session_migrations` qui maintient la table
    ``_schema_version`` et applique les migrations pendantes (T-B-14).
    """
    with session_db_connection(session_id) as conn:
        apply_session_migrations(conn)


def url_full_hash(url_path: str, url_query: str) -> uuid.UUID:
    """Hash 128-bit (UUID) d'une URL — collision-safe à grande échelle.

    T-B-09 : passage UBIGINT 64-bit → UUID 128-bit. À 100M URLs, le risque
    de collision passe de ~1/3000 à <2^-65 (négligeable).

    Bug #2 (2026-05-25) : on canonicalise ``(path, query)`` AVANT le hash
    (cf. :func:`services.url_normalize.canonicalize_for_hash`). Sans ça,
    ``/foo`` et ``/foo/`` produisent deux hashes différents → 0 overlap
    GSC↔logs alors que c'est la même URL. La canonicalisation est
    idempotente, donc un caller qui passe déjà des inputs propres voit
    le même hash qu'avant.

    ⚠️  Breaking change pour les sessions ingérées avant 2026-05-25 :
    les hashes pré-existants ne match plus les nouveaux. Pour bénéficier
    du fix sans re-ingester, il faudrait une migration ``UPDATE log_hits
    SET url_full_hash = ...`` (pas implémentée — re-ingest reste plus
    safe car ``url_query`` peut aussi différer d'une normalisation
    historique).
    """
    from logs_analyzer.services.url_normalize import canonicalize_for_hash

    canon_path, canon_query = canonicalize_for_hash(url_path, url_query)
    raw = f"{canon_path}?{canon_query}".encode("utf-8", errors="replace")
    digest = hashlib.blake2b(raw, digest_size=16).digest()
    return uuid.UUID(bytes=digest)


def hit_signature(
    ts: Any,
    client_ip: str,
    method: str,
    url_path: str,
    url_query: str,
    status: int,
) -> uuid.UUID:
    """T-B-34 — signature SHA-256 tronquée 128 bits identifiant un hit unique.

    Utilisée pour dédupliquer un upload : 2 lignes de log strictement
    identiques (même ts/IP/method/URL/status) reçoivent la même UUID,
    ce qui permet un anti-join à l'INSERT en mode ``dedup``.
    """
    ts_str = ts.isoformat() if hasattr(ts, "isoformat") else str(ts)
    raw = f"{ts_str}|{client_ip}|{method}|{url_path}|{url_query}|{status}".encode(
        "utf-8", errors="replace"
    )
    digest = hashlib.sha256(raw).digest()[:16]
    return uuid.UUID(bytes=digest)


_INSERT_COLUMNS: tuple[str, ...] = (
    "ts",
    "date",
    "hour",
    "method",
    "url_path",
    "url_query",
    "url_full_hash",
    "status",
    "bytes_sent",
    "response_time_ms",
    "client_ip",
    "user_agent",
    "referer",
    "bot_family",
    "bot_subtype",
    "bot_verified",
    "bot_spoofed",
    "bot_verification",
    "bot_verification_reason",
    "bot_verification_source",
    "bot_verified_at",
    "page_template",
    "page_indexable",
    "page_canonical_self",
    "page_depth",
    "hit_signature",
    "host",
)


def _row_to_csv_record(h: LogHit) -> tuple[Any, ...]:
    """Serialise un `LogHit` en tuple CSV-friendly (str/int/empty for NULL).

    DuckDB CSV reader interprete une cellule vide comme NULL — on emet ""
    pour les colonnes optionnelles (page_*).
    """
    sig = hit_signature(h.ts, h.client_ip, h.method, h.url_path, h.url_query, h.status)
    full_hash = url_full_hash(h.url_path, h.url_query)
    # Le schema DuckDB utilise TIMESTAMP (sans tz) — on serialise en UTC sans
    # offset car ``ts`` est deja converti UTC dans le parser. ISO 8601 sans
    # offset est interpretable directement par le scanner CSV de DuckDB.
    ts_utc = h.ts.replace(tzinfo=None) if h.ts.tzinfo is not None else h.ts
    return (
        ts_utc.isoformat(sep=" ", timespec="microseconds"),
        h.ts.date().isoformat(),
        h.ts.hour,
        h.method,
        h.url_path,
        h.url_query,
        str(full_hash),
        h.status,
        h.bytes_sent,
        h.response_time_ms,
        h.client_ip,
        (h.user_agent or "")[:500],
        (h.referer or "")[:500],
        h.bot_family,
        h.bot_subtype,
        "true" if h.bot_verified else "false",
        "true" if h.bot_spoofed else "false",
        h.bot_verification,
        h.bot_verification_reason,
        h.bot_verification_source,
        (
            h.bot_verified_at.replace(tzinfo=None).isoformat(sep=" ", timespec="microseconds")
            if h.bot_verified_at is not None
            else ""
        ),
        "",  # page_template
        "",  # page_indexable
        "",  # page_canonical_self
        "",  # page_depth
        str(sig),
        # T-B-54 — host (vhost Apache ou champ ``host`` JSON). Cellule vide
        # = NULL en DuckDB (cf NULL '' du COPY) → cohérent avec une session
        # sans virtualhost qui n'expose rien à filtrer.
        (h.host or "")[:255],
    )


def _copy_target_table(
    conn: duckdb.DuckDBPyConnection,
    table: str,
    csv_path: str,
) -> None:
    """COPY ... FROM CSV : 100x+ plus rapide qu'`executemany` sur DuckDB 1.5.

    On declare explicitement les types pour gerer les UUID, BOOLEAN et
    TIMESTAMP sans surprise (auto-detect peut se tromper sur les UUID
    quand toutes les valeurs ont la meme forme).
    """
    conn.execute(
        f"""
        COPY {table} ({", ".join(_INSERT_COLUMNS)})
        FROM '{csv_path}' (
            FORMAT CSV,
            HEADER TRUE,
            NULL '',
            QUOTE '"',
            ESCAPE '"'
        )
        """
    )


# Sentinelle utilisee pour distinguer NULL Python (None) vs string vide ('')
# dans les CSV transmis a COPY FROM. DuckDB interprete une cellule vide non
# quotee comme NULL par defaut, ce qui casse les colonnes NOT NULL DEFAULT ''
# (cf gsc_pages.url_query). On serialise None en ce sentinel et on configure
# COPY avec ``NULL '<sentinel>'`` pour que les '' restent des strings vides.
_BULK_NULL_SENTINEL = "__BULK_NULL_e8a7fc__"


def bulk_insert_via_copy(
    conn: duckdb.DuckDBPyConnection,
    table: str,
    columns: tuple[str, ...] | list[str],
    rows: list[tuple[Any, ...]],
) -> int:
    """Bulk insert generique via tempfile CSV + COPY FROM.

    Cf docstring de :func:`insert_hits` pour la motivation perf : DuckDB
    1.5.x ``executemany`` est pathologiquement lent sur WSL2 bind-mount
    (chaque row declenche du importlib._path_stat). COPY FROM contourne en
    passant par le scanner CSV C++ natif.

    Conventions de serialisation cote caller :
    - ``None``       -> NULL en base (helper l'encode via sentinel).
    - ``''``         -> string vide (preserve, ne devient PAS NULL).
    - ``datetime``   -> isoformat sans tz (le schema DuckDB est TIMESTAMP).
    - ``UUID``       -> ``str(uuid)``.
    - ``bool``       -> ``'true'`` / ``'false'``.
    """
    if not rows:
        return 0
    encoded = [tuple(_BULK_NULL_SENTINEL if v is None else v for v in row) for row in rows]
    tmp_fd, tmp_path = tempfile.mkstemp(prefix="bulk_", suffix=".csv")
    os.close(tmp_fd)
    try:
        with open(tmp_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, quoting=csv.QUOTE_MINIMAL)
            writer.writerow(list(columns))
            writer.writerows(encoded)
        # NULL escape : DuckDB attend la valeur SQL d'un literal-string.
        # On echappe les apostrophes au cas ou on changerait le sentinel.
        null_literal = _BULK_NULL_SENTINEL.replace("'", "''")
        conn.execute(
            f"""
            COPY {table} ({", ".join(columns)})
            FROM '{tmp_path}' (
                FORMAT CSV,
                HEADER TRUE,
                NULL '{null_literal}',
                QUOTE '"',
                ESCAPE '"'
            )
            """
        )
    finally:
        with suppress(OSError):
            os.unlink(tmp_path)
    return len(rows)


def insert_hits(
    session_id: str,
    hits: Iterable[LogHit],
    *,
    batch_size: int = 50_000,
    mode: str = "append",
) -> int:
    """T-B-34 — insertion delta avec signature, via COPY FROM CSV.

    `mode` :
    - ``replace`` : DELETE + COPY (TRUNCATE-like).
    - ``append``  : COPY direct (default; rétrocompat).
    - ``dedup``   : COPY dans TEMP table puis INSERT-SELECT anti-join.

    Implementation note (perf) : DuckDB 1.5 a une regression severe sur
    `executemany` qui passe par l'import machinery Python par row (2-3
    minutes pour 5000 rows sur WSL bind-mount). On contourne en serialisant
    le batch dans un CSV tempfile et en chargeant via `COPY FROM` qui passe
    par le scanner C++ natif.
    """
    if mode not in ("replace", "append", "dedup"):
        raise ValueError(f"mode must be replace|append|dedup, got {mode!r}")
    init_db(session_id)
    inserted = 0
    batch: list[tuple[Any, ...]] = []

    # Tempfile reutilise entre flushes pour eviter la creation de N fichiers.
    tmp_fd, tmp_path = tempfile.mkstemp(prefix=f"hits_{session_id[:8]}_", suffix=".csv")
    os.close(tmp_fd)

    def _flush(conn: duckdb.DuckDBPyConnection, rows: list[tuple[Any, ...]]) -> int:
        if not rows:
            return 0
        # Reecrit le CSV (tronque) pour ce batch.
        with open(tmp_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, quoting=csv.QUOTE_MINIMAL)
            writer.writerow(_INSERT_COLUMNS)
            writer.writerows(rows)

        if mode == "dedup":
            conn.execute("CREATE TEMP TABLE _incoming AS SELECT * FROM log_hits LIMIT 0;")
            try:
                _copy_target_table(conn, "_incoming", tmp_path)
                dup_n_row = conn.execute(
                    "SELECT COUNT(*) FROM _incoming i "
                    "WHERE EXISTS (SELECT 1 FROM log_hits h "
                    "WHERE h.hit_signature = i.hit_signature LIMIT 1)"
                ).fetchone()
                conn.execute(
                    """
                    INSERT INTO log_hits
                    SELECT i.* FROM _incoming i
                    WHERE NOT EXISTS (
                        SELECT 1 FROM log_hits h
                        WHERE h.hit_signature = i.hit_signature
                    )
                    """
                )
                dup_n = int(dup_n_row[0]) if dup_n_row else 0
                return len(rows) - dup_n
            finally:
                conn.execute("DROP TABLE IF EXISTS _incoming;")

        _copy_target_table(conn, "log_hits", tmp_path)
        return len(rows)

    try:
        with session_db_connection(session_id) as conn:
            # Atomicité (audit P0.2) : le DELETE du mode replace et TOUS les
            # batches sont dans une seule transaction. Un flux qui échoue en
            # cours de route (gzip corrompu, générateur qui lève, disque)
            # laisse la base exactement dans son état antérieur — en replace
            # comme en append/dedup. Sans cela, un fichier invalide
            # tardivement supprimait l'ancien jeu puis laissait des lots
            # partiels.
            conn.execute("BEGIN TRANSACTION;")
            try:
                if mode == "replace":
                    conn.execute("DELETE FROM log_hits;")
                for h in hits:
                    batch.append(_row_to_csv_record(h))
                    if len(batch) >= batch_size:
                        inserted += _flush(conn, batch)
                        batch = []
                if batch:
                    inserted += _flush(conn, batch)
                conn.execute("COMMIT;")
            except BaseException:
                with suppress(Exception):
                    conn.execute("ROLLBACK;")
                raise
    finally:
        with suppress(OSError):
            os.unlink(tmp_path)

    log.info("storage.insert_done", session_id=session_id, inserted=inserted, mode=mode)
    return inserted


def enrich_with_pages(session_id: str, pages: Iterable[dict[str, Any]]) -> int:
    init_db(session_id)
    rows = [
        (
            url_full_hash(p["url_path"], p.get("url_query", "")),
            p.get("page_template"),
            p.get("page_indexable"),
            p.get("page_canonical_self"),
            p.get("page_depth"),
        )
        for p in pages
    ]
    if not rows:
        return 0
    with session_db_connection(session_id) as conn:
        conn.execute(
            "CREATE TEMP TABLE _enrich (h UUID, t VARCHAR, i BOOLEAN, c BOOLEAN, d UTINYINT);"
        )
        bulk_insert_via_copy(conn, "_enrich", ("h", "t", "i", "c", "d"), rows)
        conn.execute(
            """
            UPDATE log_hits
            SET page_template = e.t, page_indexable = e.i,
                page_canonical_self = e.c, page_depth = e.d
            FROM _enrich e
            WHERE log_hits.url_full_hash = e.h;
            """
        )
        conn.execute("DROP TABLE _enrich;")
    return len(rows)


def session_hit_stats(session_id: str) -> dict[str, Any]:
    """Agrégats cumulés de ``log_hits`` — source de vérité des compteurs de
    session (audit P0.3).

    Les métadonnées de session doivent refléter le CUMUL réel de la base,
    pas les compteurs du dernier fichier ingéré : en multi-fichiers
    (replace puis appends), écraser avec les compteurs du fichier courant
    rendait la liste des sessions et ses KPI faux.
    """
    # Import paresseux : bot_verifier est un module lourd (regex, ranges IP)
    # dont storage n'a besoin que pour cette liste.
    from logs_analyzer.bot_verifier import AI_BOT_FAMILIES

    families = sorted(AI_BOT_FAMILIES)
    placeholders = ", ".join(["?"] * len(families))
    with session_db_connection(session_id, read_only=True) as conn:
        row = conn.execute(
            f"""
            SELECT
                COUNT(*) AS total,
                COALESCE(SUM(CASE WHEN bot_family = 'googlebot' THEN 1 ELSE 0 END), 0) AS gb,
                COALESCE(SUM(CASE WHEN bot_family IN ({placeholders}) THEN 1 ELSE 0 END), 0) AS ai,
                COALESCE(SUM(CASE WHEN bot_spoofed THEN 1 ELSE 0 END), 0) AS spoof,
                MIN(ts) AS w_start,
                MAX(ts) AS w_end
            FROM log_hits
            """,  # noqa: S608 — placeholders générés depuis une whitelist Python
            tuple(families),
        ).fetchone()
    if row is None:
        return {
            "total_hits": 0,
            "googlebot_hits": 0,
            "ai_bot_hits": 0,
            "spoofed_hits": 0,
            "window_start": None,
            "window_end": None,
        }
    total, gb, ai, spoof, w_start, w_end = row
    return {
        "total_hits": int(total or 0),
        "googlebot_hits": int(gb or 0),
        "ai_bot_hits": int(ai or 0),
        "spoofed_hits": int(spoof or 0),
        "window_start": w_start,
        "window_end": w_end,
    }


def query(session_id: str, sql: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    with session_db_connection(session_id, read_only=True) as conn:
        rows: list[tuple[Any, ...]] = conn.execute(sql, params).fetchall()
        return rows


def query_dict(session_id: str, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with session_db_connection(session_id, read_only=True) as conn:
        cur = conn.execute(sql, params)
        cols = [d[0] for d in cur.description] if cur.description else []
        return [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]


def db_exists(session_id: str) -> bool:
    return session_db_path(session_id).exists()


def db_drop(session_id: str) -> None:
    path = session_db_path(session_id)
    if path.exists():
        path.unlink()


# ---------------------------------------------------------------------------
# T-B-28 — sitemap_urls
# ---------------------------------------------------------------------------


def _parse_lastmod(text: str | None) -> Any:
    """Convertit un ``lastmod`` ISO-ish en datetime, sinon None.

    Accepte ISO 8601 (avec/sans Z, avec offset) et la forme date pure
    YYYY-MM-DD. Tout autre format → None (silencieux).
    """
    if not text:
        return None
    from datetime import datetime

    raw = text.strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        try:
            return datetime.fromisoformat(raw + "T00:00:00")
        except ValueError:
            return None


def replace_sitemap_urls(
    session_id: str,
    urls: Iterable[Any],
    *,
    source_sitemap: str,
) -> int:
    """Remplace intégralement les URLs sitemap d'une session.

    `urls` : iterable de ``SitemapUrl`` (services.sitemap_service) ou
    objets équivalents (avec attributs `loc`, `lastmod`, `changefreq`,
    `priority`).
    """
    init_db(session_id)
    from urllib.parse import urlsplit

    rows: list[tuple[Any, ...]] = []
    for u in urls:
        loc = getattr(u, "loc", None) or u["loc"]
        parts = urlsplit(loc)
        path = parts.path or "/"
        query = parts.query or ""
        rows.append(
            (
                path,
                query,
                url_full_hash(path, query),
                _parse_lastmod(getattr(u, "lastmod", None)),
                getattr(u, "changefreq", None),
                getattr(u, "priority", None),
                source_sitemap,
            )
        )
    with session_db_connection(session_id) as conn:
        conn.execute("DELETE FROM sitemap_urls;")
        if rows:
            bulk_insert_via_copy(
                conn,
                "sitemap_urls",
                (
                    "url_path",
                    "url_query",
                    "url_full_hash",
                    "lastmod",
                    "changefreq",
                    "priority",
                    "source_sitemap",
                ),
                rows,
            )
    log.info("storage.sitemap_replace", session_id=session_id, urls=len(rows))
    return len(rows)


def sitemap_url_count(session_id: str) -> int:
    if not db_exists(session_id):
        return 0
    with session_db_connection(session_id, read_only=True) as conn:
        row = conn.execute("SELECT COUNT(*) FROM sitemap_urls").fetchone()
    return int(row[0]) if row else 0


# ---------------------------------------------------------------------------
# Phase A — enrichissement log_hits depuis crawl_pages
# ---------------------------------------------------------------------------


def enrich_log_hits_from_crawl(
    session_id: str,
    *,
    import_id: str | None = None,
) -> int:
    """Met à jour ``log_hits`` à partir d'un import CrawlObserver.

    Renseigne ``page_indexable``, ``page_canonical_self``, ``page_depth``
    sur tous les hits dont le ``url_full_hash`` matche une page crawlée.

    Args:
        session_id: UUID de la session ``logs-analyzer``.
        import_id: si fourni, restreint l'enrichissement à un import
            précis. Sinon utilise toutes les ``crawl_pages`` (utile en
            mode ``replace_existing=True``).

    Returns:
        Nombre de pages distinctes utilisées comme source.
    """
    init_db(session_id)
    with session_db_connection(session_id) as conn:
        if import_id:
            row = conn.execute(
                "SELECT COUNT(*) FROM crawl_pages WHERE import_id = ?",
                (import_id,),
            ).fetchone()
        else:
            row = conn.execute("SELECT COUNT(*) FROM crawl_pages").fetchone()
        n = int(row[0]) if row else 0
        if n == 0:
            return 0

        where = "WHERE import_id = ?" if import_id else ""
        params = (import_id,) if import_id else ()
        # Une URL peut apparaitre dans plusieurs imports si replace_existing
        # est False. On prend la valeur la plus recente (max crawled_at).
        conn.execute(
            f"""
            CREATE TEMP TABLE _crawl_enrich AS
            SELECT url_full_hash,
                   ANY_VALUE(is_indexable)        AS is_indexable,
                   ANY_VALUE(canonical_is_self)   AS canonical_is_self,
                   ANY_VALUE(depth)               AS depth
            FROM (
                SELECT url_full_hash, is_indexable, canonical_is_self, depth,
                       ROW_NUMBER() OVER (
                           PARTITION BY url_full_hash
                           ORDER BY crawled_at DESC NULLS LAST
                       ) AS rn
                FROM crawl_pages {where}
            ) t
            WHERE rn = 1
            GROUP BY url_full_hash;
            """,  # noqa: S608
            params,
        )
        conn.execute(
            """
            UPDATE log_hits
            SET page_indexable      = e.is_indexable,
                page_canonical_self = e.canonical_is_self,
                page_depth          = CASE
                    WHEN e.depth IS NULL THEN log_hits.page_depth
                    WHEN e.depth > 255 THEN 255
                    ELSE CAST(e.depth AS UTINYINT)
                END
            FROM _crawl_enrich e
            WHERE log_hits.url_full_hash = e.url_full_hash;
            """
        )
        conn.execute("DROP TABLE _crawl_enrich;")
    return n
