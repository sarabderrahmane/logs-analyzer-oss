"""Pipeline d'ingestion : upload → parse → bot verify → store.

T-B-07 : utilise désormais le store IP ranges du singleton process
``IpRangesService`` (au lieu de re-fetcher à chaque ingest).

T-B-08 : phase 2 post-insert — pour les bots éligibles à FCrDNS
(Anthropic, Bingbot, Yandex, Amazonbot, Applebot, Meta, Bytespider...),
on agrège les `(client_ip, family)` distincts, on les vérifie en pool
asyncio Semaphore puis on met à jour DuckDB via une seule jointure
sur table temporaire. Évite le N*lookup serial.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import structlog

from logs_analyzer import metadata
from logs_analyzer.bot_verifier import (
    INCONCLUSIVE,
    NOT_APPLICABLE,
    fcrdns_check_detailed,
    fcrdns_supported_families,
    is_ai_bot,
)
from logs_analyzer.config import get_settings
from logs_analyzer.parsers import LogParseError, resolve_timezone, stream_parse
from logs_analyzer.schema import LogHit
from logs_analyzer.services.bot_service import get_bot_service
from logs_analyzer.services.log_manager import (
    DEFAULT_ERROR_SAMPLE_CAP,
    finalize_ingest_file,
    record_ingest_file_start,
    record_parse_error,
)
from logs_analyzer.services.url_normalize import normalize_url_query
from logs_analyzer.storage import (
    bulk_insert_via_copy,
    insert_hits,
    session_db_connection,
    session_hit_stats,
)

log = structlog.get_logger()


@dataclass
class IngestResult:
    session_id: str
    file_name: str
    total_hits: int
    googlebot_hits: int
    ai_bot_hits: int
    spoofed_hits: int
    window_start: datetime | None
    window_end: datetime | None


def _verify_iter(hits: Iterator[LogHit]) -> Iterator[LogHit]:
    """T-B-55 — itère sur les hits en classifiant via ``bot_service`` (LRU).

    Sur 1M+ hits avec un faible nombre de (UA, IP) distincts (cas réel :
    quelques dizaines de Googlebot IPs × quelques UA → ~200 combinaisons),
    le cache hit ratio dépasse 99%. Le coût ``verify_sync`` devient
    quasi-fixe au lieu de N × (regex UA + lookup IP networks).
    """
    settings = get_settings()
    strip_enabled = settings.tracking_params_strip_enabled
    strip_keys = settings.tracking_params_strip if strip_enabled else []
    svc = get_bot_service()
    checked_at = datetime.now(UTC)
    for h in hits:
        # EXT-4 — URL normalization : retire les params de tracking AVANT
        # toute classification / hashing pour ne pas exploser la cardinalite
        # de url_full_hash sur des params bruit. Le referer reste intact.
        if strip_enabled and h.url_query:
            h.url_query = normalize_url_query(h.url_query, strip_keys)
        res = svc.verify_cached(user_agent=h.user_agent, client_ip=h.client_ip)
        h.bot_family = res.family
        h.bot_subtype = res.subtype
        h.bot_verified = res.verified
        h.bot_spoofed = res.spoofed
        h.bot_verification = res.status
        h.bot_verification_reason = res.reason
        h.bot_verification_source = res.source
        h.bot_verified_at = checked_at if res.status != NOT_APPLICABLE else None
        yield h


async def ingest(
    *,
    session_id: str,
    file_path: Path,
    file_name: str,
    mode: str = "append",
    job_id: str | None = None,
    timezone_override: str | None = None,
    response_time_unit: str | None = None,
) -> IngestResult:
    """Pipeline complet : update metadata → parse → verify (sync) → store →
    FCrDNS post-insert (async pool) → metadata finalize.

    `mode` ∈ ``{replace, append, dedup}`` (T-B-34).

    Phase 5.2 étape 3 — ``timezone_override`` (nom IANA ou offset ISO,
    appliqué aux lignes sans fuseau) et ``response_time_unit``
    (``auto|s|ms|us``) sont les choix faits dans le wizard d'upload ;
    ``None`` = réglages serveur (DEFAULT_LOG_TIMEZONE /
    APACHE_RESPONSE_TIME_UNIT).

    Phase D — Log Manager : enregistre un row ``ingest_files`` au début et
    finalise les compteurs / erreurs à la fin (ou en cas d'échec).
    """
    metadata.update_session(session_id, status="processing", file_name=file_name)

    settings = get_settings()
    started_monotonic = time.monotonic()

    ingest_file_id = record_ingest_file_start(
        session_id,
        file_name=file_name,
        file_path=str(file_path),
        job_id=job_id,
        mode=mode,
    )
    detected_format: str | None = None
    error_count = 0

    def _on_format(fmt: str) -> None:
        nonlocal detected_format
        detected_format = fmt

    def _on_error(err: LogParseError) -> None:
        nonlocal error_count
        error_count += 1
        if error_count <= DEFAULT_ERROR_SAMPLE_CAP:
            try:
                record_parse_error(
                    session_id,
                    ingest_file_id=ingest_file_id,
                    error=err,
                )
            except Exception as exc:
                log.warning("log_manager.error_record_failed", error=str(exc))

    try:
        total = 0
        gb = 0
        ai = 0
        spoof = 0
        seo_visit = 0
        win_start: datetime | None = None
        win_end: datetime | None = None

        # Overrides du wizard (5.2 étape 3). ``resolve_timezone`` est strict :
        # l'API a déjà validé, mais on revalide ici (appels programmatiques).
        override_tz = resolve_timezone(timezone_override) if timezone_override else None

        def _instr() -> Iterator[LogHit]:
            nonlocal total, gb, ai, spoof, seo_visit, win_start, win_end
            parsed_iter = stream_parse(
                file_path,
                default_tz=override_tz,
                response_time_unit=response_time_unit,
                on_error=_on_error,
                on_format=_on_format,
            )
            for h in _verify_iter(parsed_iter):
                total += 1
                if win_start is None or h.ts < win_start:
                    win_start = h.ts
                if win_end is None or h.ts > win_end:
                    win_end = h.ts
                if h.bot_family == "googlebot":
                    gb += 1
                elif is_ai_bot(h.bot_family):
                    ai += 1
                if h.bot_spoofed:
                    spoof += 1
                # Heuristique simple SEO visit : referer Google/Bing/DuckDuckGo
                # pour un user-agent humain (pas un bot identifié).
                if h.bot_family == "human" and h.referer:
                    ref = h.referer.lower()
                    if (
                        "google." in ref
                        or "bing.com" in ref
                        or "duckduckgo.com" in ref
                        or "yahoo." in ref
                    ):
                        seo_visit += 1
                yield h

        insert_hits(session_id, _instr(), mode=mode)

        # T-B-08 — Phase 2 : FCrDNS post-insert pour bots sans IP range publié.
        fcrdns_stats = await _fcrdns_post_insert(session_id)

        # Audit P0.3 — les compteurs de session sont recalculés depuis
        # DuckDB (cumul réel toutes ingestions confondues), pas depuis les
        # compteurs du fichier courant : en append/dedup, ces derniers
        # écrasaient total_hits & co avec le seul dernier fichier. Couvre
        # aussi le re-comptage des spoofs post-FCrDNS et le cas dedup où
        # inserted < total lu. IngestResult, lui, garde les compteurs du
        # fichier courant (sémantique par fichier, sommée par ingest_task).
        session_stats = session_hit_stats(session_id)

        duration_ms = int((time.monotonic() - started_monotonic) * 1000)

        finalize_ingest_file(
            session_id,
            ingest_file_id,
            status="processed",
            detected_format=detected_format,
            timezone_assumed=timezone_override or settings.default_log_timezone,
            total_lines=total + error_count,
            parsed_hits=total,
            rejected_lines=error_count,
            bot_hits=gb + ai,
            seo_visit_hits=seo_visit,
            duration_ms=duration_ms,
            window_start=win_start,
            window_end=win_end,
        )

        win_start_db = session_stats["window_start"]
        win_end_db = session_stats["window_end"]
        metadata.update_session(
            session_id,
            status="processed",
            total_hits=session_stats["total_hits"],
            googlebot_hits=session_stats["googlebot_hits"],
            ai_bot_hits=session_stats["ai_bot_hits"],
            spoofed_hits=session_stats["spoofed_hits"],
            window_start=win_start_db.isoformat() if win_start_db else None,
            window_end=win_end_db.isoformat() if win_end_db else None,
        )

        log.info(
            "ingester.done",
            session_id=session_id,
            total=total,
            gb=gb,
            ai=ai,
            spoof=spoof,
            seo_visit=seo_visit,
            rejected=error_count,
            fcrdns_lookups=fcrdns_stats["lookups_done"],
            fcrdns_updated=fcrdns_stats["updated_rows"],
        )
        return IngestResult(
            session_id=session_id,
            file_name=file_name,
            total_hits=total,
            googlebot_hits=gb,
            ai_bot_hits=ai,
            spoofed_hits=spoof,
            window_start=win_start,
            window_end=win_end,
        )
    except Exception as exc:
        duration_ms = int((time.monotonic() - started_monotonic) * 1000)
        try:
            finalize_ingest_file(
                session_id,
                ingest_file_id,
                status="failed",
                detected_format=detected_format,
                timezone_assumed=timezone_override or settings.default_log_timezone,
                rejected_lines=error_count,
                duration_ms=duration_ms,
                error=str(exc),
            )
        except Exception as fin_exc:
            log.warning("log_manager.finalize_failed", error=str(fin_exc))
        log.exception("ingester.failed", session_id=session_id, error=str(exc))
        metadata.update_session(session_id, status="failed", error=str(exc)[:1000])
        raise


# ---------------------------------------------------------------------------
# T-B-08 — FCrDNS post-insert
# ---------------------------------------------------------------------------


async def _fcrdns_post_insert(session_id: str) -> dict[str, int]:
    """Phase 2 : applique FCrDNS aux bots qui en ont besoin.

    Retourne dict({lookups_done, updated_rows, capped, families_processed}).
    """
    settings = get_settings()
    families = fcrdns_supported_families()

    # 1. Récupère les pairs distinctes (ip, family) à vérifier — uniquement
    #    les hits ``inconclusive`` en attente de FCrDNS (verify_sync n'a pas
    #    tranché). Les inconclusive pour IP privée / ranges indisponibles ne
    #    sont pas retentés : le reverse DNS n'y apporterait rien.
    families_list = sorted(families)
    placeholders = ",".join(["?"] * len(families_list))
    with session_db_connection(session_id, read_only=True) as conn:
        rows = conn.execute(
            f"""
            SELECT DISTINCT client_ip, bot_family
            FROM log_hits
            WHERE bot_family IN ({placeholders})
              AND bot_verification = 'inconclusive'
              AND bot_verification_reason IN ('fcrdns_pending', 'reverse_dns_timeout',
                                              'reverse_dns_dns_error', 'dns_timeout')
              AND client_ip IS NOT NULL
              AND client_ip <> ''
            """,  # noqa: S608 — placeholders construits depuis whitelist Python
            tuple(families_list),
        ).fetchall()

    if not rows:
        return {
            "lookups_done": 0,
            "updated_rows": 0,
            "capped": 0,
            "families_processed": 0,
        }

    cap = settings.fcrdns_max_lookups_per_session
    capped = 0
    if len(rows) > cap:
        log.warning(
            "ingester.fcrdns_capped",
            session_id=session_id,
            distinct_pairs=len(rows),
            cap=cap,
        )
        capped = len(rows) - cap
        rows = rows[:cap]

    # 2. Pool async de lookups — résultat tri-valué (audit P1) : un timeout
    #    DNS reste ``inconclusive`` (raison ``dns_timeout``), il ne bascule
    #    plus jamais en ``spoofed``.
    sem = asyncio.Semaphore(settings.fcrdns_concurrency)

    async def _check_one(ip: str, family: str) -> tuple[str, str, str, str]:
        async with sem:
            from logs_analyzer.bot_verifier import _FCRDNS_DOMAINS

            domains = _FCRDNS_DOMAINS.get(family, set())
            if not domains:
                return (ip, family, INCONCLUSIVE, "no_fcrdns_domains")
            try:
                status, reason = await asyncio.wait_for(
                    fcrdns_check_detailed(ip, domains),
                    timeout=settings.fcrdns_timeout_s,
                )
            except (TimeoutError, OSError):
                status, reason = INCONCLUSIVE, "dns_timeout"
            return (ip, family, status, reason)

    results = await asyncio.gather(
        *[_check_one(str(ip), str(family)) for ip, family in rows],
        return_exceptions=False,
    )

    # 3. Batch update via temp table
    checked_at = datetime.now(UTC).replace(tzinfo=None).isoformat(sep=" ")
    with session_db_connection(session_id) as conn:
        conn.execute(
            "CREATE TEMP TABLE _fcrdns_results "
            "(ip VARCHAR, family VARCHAR, status VARCHAR, reason VARCHAR);"
        )
        bulk_insert_via_copy(
            conn,
            "_fcrdns_results",
            ("ip", "family", "status", "reason"),
            results,
        )
        conn.execute(
            """
            UPDATE log_hits
            SET bot_verification = r.status,
                bot_verification_reason = r.reason,
                bot_verification_source = 'fcrdns',
                bot_verified = (r.status = 'verified'),
                bot_spoofed = (r.status = 'spoofed'),
                bot_verified_at = ?::TIMESTAMP
            FROM _fcrdns_results r
            WHERE log_hits.client_ip = r.ip
              AND log_hits.bot_family = r.family;
            """,
            (checked_at,),
        )
        # Compte des rows touchées
        updated = conn.execute(
            """
            SELECT COUNT(*)
            FROM log_hits h
            JOIN _fcrdns_results r
              ON h.client_ip = r.ip AND h.bot_family = r.family
            """
        ).fetchone()
        conn.execute("DROP TABLE _fcrdns_results;")

    log.info(
        "ingester.fcrdns_done",
        session_id=session_id,
        lookups_done=len(results),
        verified=sum(1 for _, _, st, _ in results if st == "verified"),
        spoofed=sum(1 for _, _, st, _ in results if st == "spoofed"),
        inconclusive=sum(1 for _, _, st, _ in results if st == INCONCLUSIVE),
        capped=capped,
    )
    return {
        "lookups_done": len(results),
        "updated_rows": int(updated[0]) if updated else 0,
        "capped": capped,
        "families_processed": len({f for _, f, _, _ in results}),
    }
