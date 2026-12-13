"""KPIs précalculés à partir des log_hits DuckDB.

Fonctions read-only utilisées par les endpoints analytics + les checks Cat 10.
"""

from __future__ import annotations

from typing import Any

from logs_analyzer.observability.slow_query import timed_query
from logs_analyzer.storage import db_exists, query, query_dict, session_db_connection


def _cursor_dicts(cur: Any) -> list[dict[str, Any]]:
    cols = [d[0] for d in cur.description] if cur.description else []
    return [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]


def stats_summary(
    session_id: str,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
) -> dict[str, Any]:
    """Synthèse globale : volumes + ratios.

    T-B-30 : si ``date_from`` / ``date_to`` (ISO ``YYYY-MM-DD``) sont
    fournis, restreint la fenêtre.
    """
    if not db_exists(session_id):
        return {}
    where: list[str] = []
    params: list[Any] = []
    if date_from:
        where.append("date >= ?")
        params.append(date_from)
    if date_to:
        where.append("date <= ?")
        params.append(date_to)
    where_clause = ("WHERE " + " AND ".join(where)) if where else ""
    sql = (
        """
        SELECT
            COUNT(*) AS total_hits,
            COUNT(DISTINCT url_full_hash) AS unique_urls,
            COUNT(DISTINCT client_ip) AS unique_ips,
            MIN(ts) AS first_hit,
            MAX(ts) AS last_hit
        FROM log_hits
        """
        + where_clause
    )
    base = query(session_id, sql, tuple(params))
    total, urls, ips, first, last = base[0] if base else (0, 0, 0, None, None)
    return {
        "total_hits": int(total or 0),
        "unique_urls": int(urls or 0),
        "unique_ips": int(ips or 0),
        "window_start": first.isoformat() if first else None,
        "window_end": last.isoformat() if last else None,
        "window_days": ((last - first).days + 1 if first and last else 0),
    }


def _quantile(values: list[float], q: float) -> float:
    """Quantile linéaire (interpolation) — évite une dépendance numpy."""
    if not values:
        return 0.0
    s = sorted(values)
    if len(s) == 1:
        return s[0]
    pos = q * (len(s) - 1)
    lo = int(pos)
    frac = pos - lo
    if lo + 1 < len(s):
        return s[lo] + frac * (s[lo + 1] - s[lo])
    return s[lo]


def _arrival_lag(conn: Any, *, max_listed: int = 20) -> dict[str, Any] | None:
    """Phase 6.3 — retard d'arrivée des logs, par fichier ingéré.

    L'écart entre le dernier événement d'un fichier (``window_end``, temps
    d'événement) et l'instant où il a été ingéré (``ingested_at``) mesure
    la fraîcheur réelle de la collecte : des logs livrés 3 jours en retard
    rendent le « aujourd'hui » du produit trompeur. La granularité est le
    fichier (un batch arrive en retard, pas un hit isolé — un ``ingested_at``
    par hit ne ferait que dupliquer celui du fichier).

    Retourne ``None`` si aucun fichier ingéré exploitable (table absente,
    imports sans fenêtre temporelle, ex. crawlobserver).
    """
    has_table = conn.execute(
        "SELECT 1 FROM information_schema.tables WHERE table_name = 'ingest_files'"
    ).fetchone()
    if not has_table:
        return None
    rows = conn.execute(
        """
        SELECT file_name, window_end, ingested_at,
               date_diff('second', window_end, ingested_at) AS lag_seconds,
               parsed_hits
        FROM ingest_files
        WHERE status = 'processed' AND window_end IS NOT NULL
          AND ingested_at IS NOT NULL
        ORDER BY ingested_at DESC
        """
    ).fetchall()
    if not rows:
        return None

    # Retard en heures, borné à 0 (un ingested_at antérieur au dernier
    # événement traduit un décalage d'horloge/timezone, pas une avance réelle).
    lags_h = [max(0.0, int(lag) / 3600.0) for _, _, _, lag, _ in rows]
    late_threshold = 24
    late = sum(1 for h in lags_h if h > late_threshold)
    files = [
        {
            "file_name": str(name),
            "window_end": win_end.isoformat(),
            "ingested_at": ing_at.isoformat(),
            "lag_hours": round(max(0.0, int(lag) / 3600.0), 2),
            "parsed_hits": int(hits),
        }
        for name, win_end, ing_at, lag, hits in rows[:max_listed]
    ]
    return {
        "files_measured": len(rows),
        "median_lag_hours": round(_quantile(lags_h, 0.5), 2),
        "p90_lag_hours": round(_quantile(lags_h, 0.9), 2),
        "max_lag_hours": round(max(lags_h), 2),
        "late_threshold_hours": late_threshold,
        "late_files": late,
        "late_pct": round(100.0 * late / len(rows), 2),
        "most_recent_event": max(r[1] for r in rows).isoformat(),
        "most_recent_ingest": max(r[2] for r in rows).isoformat(),
        "files": files,
        "files_truncated": len(rows) > max_listed,
    }


def _format_drift(conn: Any, *, max_listed: int = 20) -> dict[str, Any] | None:
    """Phase 6.3 — dérive de format des logs (fiabilité du parsing).

    Deux signaux, tous deux depuis ``ingest_files`` :

    - **plusieurs formats détectés** sur la même session (ex. passage de
      ``combined`` à un JSON) : l'extraction des champs change en cours de
      route, faussant silencieusement les analyses ;
    - **taux de rejet élevé** sur un fichier (``rejected_lines`` /
      ``total_lines``) : signature d'un format qui a dérivé et de lignes
      qui ne parsent plus.

    Retourne ``None`` si aucun fichier ingéré exploitable.
    """
    has_table = conn.execute(
        "SELECT 1 FROM information_schema.tables WHERE table_name = 'ingest_files'"
    ).fetchone()
    if not has_table:
        return None

    fmt_rows = conn.execute(
        """
        SELECT detected_format,
               COUNT(*) AS files,
               COALESCE(SUM(parsed_hits), 0) AS hits,
               MIN(ingested_at) AS first_ingest,
               MAX(ingested_at) AS last_ingest
        FROM ingest_files
        WHERE status = 'processed' AND detected_format IS NOT NULL
        GROUP BY detected_format
        ORDER BY hits DESC
        """
    ).fetchall()
    if not fmt_rows:
        return None

    rej_rows = conn.execute(
        """
        SELECT file_name, detected_format, rejected_lines, total_lines, ingested_at
        FROM ingest_files
        WHERE status = 'processed' AND total_lines > 0
        ORDER BY ingested_at DESC
        """
    ).fetchall()

    threshold_pct = 5.0
    total_lines = sum(int(t) for _, _, _, t, _ in rej_rows)
    total_rejected = sum(int(r) for _, _, r, _, _ in rej_rows)
    high_rejection = [
        {
            "file_name": str(name),
            "detected_format": str(fmt or ""),
            "rejected_lines": int(rej),
            "total_lines": int(tot),
            "rejected_pct": round(100.0 * int(rej) / int(tot), 2),
            "ingested_at": ing.isoformat(),
        }
        for name, fmt, rej, tot, ing in rej_rows
        if int(tot) > 0 and 100.0 * int(rej) / int(tot) > threshold_pct
    ][:max_listed]

    formats = [
        {
            "detected_format": str(fmt),
            "files": int(files),
            "parsed_hits": int(hits),
            "first_ingest": first.isoformat(),
            "last_ingest": last.isoformat(),
        }
        for fmt, files, hits, first, last in fmt_rows
    ]
    return {
        "formats": formats,
        "multiple_formats": len(formats) > 1,
        "rejection_threshold_pct": threshold_pct,
        "high_rejection_files": high_rejection,
        "overall_rejected_pct": round(100.0 * total_rejected / max(1, total_lines), 2),
        "files_measured": sum(int(f["files"]) for f in formats),
    }


def coverage_gaps(session_id: str, *, max_listed: int = 100) -> dict[str, Any]:
    """Phase 6.3 (audit — écart Oncrawl) : complétude temporelle des logs.

    Détecte les trous de collecte qui faussent silencieusement toutes les
    analyses (un jour de logs perdu = chute artificielle du crawl) :

    - ``missing_days`` : jours SANS AUCUN hit entre le premier et le
      dernier jour de la session ;
    - ``partial_days`` : jours intermédiaires dont la couverture horaire
      est incomplète (< 24 heures distinctes) — le premier et le dernier
      jour sont naturellement partiels et donc exclus ;
    - ``day_coverage_pct`` : jours présents / jours attendus.

    Les listes sont plafonnées à ``max_listed`` entrées (``*_truncated``
    le signale) pour rester exploitables sur des sessions de plusieurs
    années.
    """
    if not db_exists(session_id):
        return {}
    with (
        timed_query(label="coverage_gaps", session_id=session_id),
        session_db_connection(session_id, read_only=True) as conn,
    ):
        # Jours attendus (calendrier continu) vs jours présents.
        day_rows = conn.execute(
            """
            WITH bounds AS (
                SELECT MIN(date) AS d_min, MAX(date) AS d_max FROM log_hits
            ),
            expected AS (
                SELECT UNNEST(generate_series(d_min, d_max, INTERVAL 1 DAY))::DATE AS day
                FROM bounds
            ),
            present AS (
                SELECT DISTINCT date AS day FROM log_hits
            )
            SELECT e.day, p.day IS NOT NULL AS has_hits
            FROM expected e
            LEFT JOIN present p USING (day)
            ORDER BY e.day
            """
        ).fetchall()
        if not day_rows:
            return {}

        # Couverture horaire des jours intermédiaires présents.
        hour_rows = conn.execute(
            """
            SELECT date, COUNT(DISTINCT hour) AS hours_present,
                   LIST(DISTINCT hour ORDER BY hour) AS hours
            FROM log_hits
            GROUP BY date
            HAVING COUNT(DISTINCT hour) < 24
            ORDER BY date
            """
        ).fetchall()

        # Étape 3 — duplications : la même ligne (ts + IP + URL + UA +
        # status) ingérée plusieurs fois, signature d'un fichier uploadé
        # deux fois ou d'une rotation qui se chevauche. On compte les
        # occurrences excédentaires et les jours où elles se concentrent.
        dup_total_row = conn.execute(
            """
            SELECT COALESCE(SUM(c - 1), 0) AS dup_hits, COALESCE(SUM(c), 0) AS total
            FROM (
                SELECT COUNT(*) AS c
                FROM log_hits
                GROUP BY ts, client_ip, url_full_hash, user_agent, status
            )
            """
        ).fetchone()
        dup_day_rows = conn.execute(
            """
            SELECT date, SUM(c - 1) AS dup_hits
            FROM (
                SELECT date, COUNT(*) AS c
                FROM log_hits
                GROUP BY date, ts, client_ip, url_full_hash, user_agent, status
                HAVING COUNT(*) > 1
            )
            GROUP BY date
            ORDER BY dup_hits DESC, date
            LIMIT 10
            """
        ).fetchall()

        # Étape 3 — couverture par host (vhost). Un host livré une seule
        # journée ou disparu en cours de fenêtre = source de logs qui
        # s'est arrêtée. Le host est stocké '' quand le format n'expose
        # pas de virtualhost : dans ce cas la ventilation n'a pas de sens
        # et la liste reste vide.
        host_rows = conn.execute(
            """
            SELECT host,
                   COUNT(*) AS hits,
                   COUNT(DISTINCT date) AS days_present,
                   MIN(date) AS first_day,
                   MAX(date) AS last_day
            FROM log_hits
            WHERE host IS NOT NULL AND host <> ''
            GROUP BY host
            ORDER BY hits DESC
            LIMIT 20
            """
        ).fetchall()
        distinct_hosts = conn.execute(
            "SELECT COUNT(DISTINCT host) FROM log_hits WHERE host IS NOT NULL AND host <> ''"
        ).fetchone()

        # Étape 4 — retard d'arrivée des logs (fraîcheur de la collecte),
        # calculé depuis ingest_files (fenêtre événement vs ingestion).
        arrival_lag = _arrival_lag(conn)

        # Étape 5 — dérive de format (plusieurs formats / rejets élevés).
        format_drift = _format_drift(conn)

    first_day = day_rows[0][0]
    last_day = day_rows[-1][0]
    missing = [str(day) for day, has_hits in day_rows if not has_hits]
    days_expected = len(day_rows)
    days_present = days_expected - len(missing)

    partial: list[dict[str, Any]] = []
    for date_val, hours_present, hours in hour_rows:
        # Bords de fenêtre : partiels par construction, pas des trous.
        if date_val in (first_day, last_day):
            continue
        present_set = {int(h) for h in hours}
        partial.append(
            {
                "date": str(date_val),
                "hours_present": int(hours_present),
                "missing_hours": [h for h in range(24) if h not in present_set],
            }
        )

    dup_hits = int(dup_total_row[0]) if dup_total_row else 0
    total_hits = int(dup_total_row[1]) if dup_total_row else 0
    hosts = [
        {
            "host": str(host),
            "hits": int(hits),
            "days_present": int(days_present_h),
            "days_expected": (last_d - first_d).days + 1,
            "first_day": str(first_d),
            "last_day": str(last_d),
        }
        for host, hits, days_present_h, first_d, last_d in host_rows
    ]

    return {
        "window_start": str(first_day),
        "window_end": str(last_day),
        "days_expected": days_expected,
        "days_present": days_present,
        "day_coverage_pct": round(100.0 * days_present / max(1, days_expected), 2),
        "missing_days": missing[:max_listed],
        "missing_days_truncated": len(missing) > max_listed,
        "partial_days": partial[:max_listed],
        "partial_days_truncated": len(partial) > max_listed,
        "duplicate_hits": dup_hits,
        "duplicate_pct": round(100.0 * dup_hits / max(1, total_hits), 2),
        "duplicate_days": [{"date": str(d), "duplicate_hits": int(n)} for d, n in dup_day_rows],
        "hosts": hosts,
        "hosts_truncated": int(distinct_hosts[0] if distinct_hosts else 0) > len(hosts),
        "arrival_lag": arrival_lag,
        "format_drift": format_drift,
    }


def hits_by_bot_family(
    session_id: str,
    *,
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
) -> list[dict[str, Any]]:
    """Comptage par bot_family avec auth ratio."""
    if not db_exists(session_id):
        return []
    where = f"WHERE {filters_clause}" if filters_clause else ""
    return query_dict(
        session_id,
        f"""
        SELECT
            bot_family,
            COUNT(*) AS hits,
            SUM(CASE WHEN bot_verified THEN 1 ELSE 0 END) AS verified,
            SUM(CASE WHEN bot_spoofed THEN 1 ELSE 0 END) AS spoofed,
            SUM(CASE WHEN bot_verification = 'inconclusive' THEN 1 ELSE 0 END) AS inconclusive,
            ROUND(AVG(response_time_ms)::DOUBLE, 1) AS avg_response_ms
        FROM log_hits
        {where}
        GROUP BY bot_family
        ORDER BY hits DESC
        """,  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        tuple(filters_params or []),
    )


def dashboard_summary(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    top_limit: int = 25,
) -> dict[str, Any]:
    """Dashboard landing payload in one DuckDB connection.

    Regroupe les widgets SSR les plus visibles pour eviter plusieurs
    allers-retours HTTP et plusieurs ouvertures DuckDB au chargement.
    """
    if not db_exists(session_id):
        return {
            "bots": [],
            "waste": {},
            "timeline": [],
            "frequency": {},
            "top_urls": [],
        }
    with (
        timed_query(label="dashboard_summary", session_id=session_id),
        session_db_connection(session_id, read_only=True) as conn,
    ):
        bots = _cursor_dicts(
            conn.execute(
                """
                SELECT
                    bot_family,
                    COUNT(*) AS hits,
                    SUM(CASE WHEN bot_verified THEN 1 ELSE 0 END) AS verified,
                    SUM(CASE WHEN bot_spoofed THEN 1 ELSE 0 END) AS spoofed,
                    SUM(CASE WHEN bot_verification = 'inconclusive' THEN 1 ELSE 0 END)
                        AS inconclusive,
                    ROUND(AVG(response_time_ms)::DOUBLE, 1) AS avg_response_ms
                FROM log_hits
                GROUP BY bot_family
                ORDER BY hits DESC
                """
            )
        )

        waste_row = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status >= 400 AND status < 500 THEN 1 ELSE 0 END) AS hits_4xx,
                SUM(CASE WHEN status >= 500 THEN 1 ELSE 0 END) AS hits_5xx,
                SUM(CASE WHEN status >= 300 AND status < 400 THEN 1 ELSE 0 END) AS hits_3xx,
                SUM(CASE WHEN page_indexable IS FALSE THEN 1 ELSE 0 END) AS hits_noindex,
                SUM(CASE WHEN url_query <> '' THEN 1 ELSE 0 END) AS hits_with_params,
                SUM(CASE WHEN url_path LIKE '%.js' OR url_path LIKE '%.css'
                              OR url_path LIKE '%.woff%' OR url_path LIKE '%.ttf'
                              OR url_path LIKE '%.png' OR url_path LIKE '%.jpg'
                              OR url_path LIKE '%.svg' OR url_path LIKE '%.gif'
                         THEN 1 ELSE 0 END) AS hits_static
            FROM log_hits
            WHERE bot_family = ?
            """,
            (bot_family,),
        ).fetchone()
        total, h4, h5, h3, hni, hp, hs = waste_row if waste_row else (0, 0, 0, 0, 0, 0, 0)
        total = int(total or 0)
        h4 = int(h4 or 0)
        h5 = int(h5 or 0)
        h3 = int(h3 or 0)
        hni = int(hni or 0)
        hp = int(hp or 0)
        hs = int(hs or 0)
        waste = {
            "total": total,
            "hits_4xx": h4,
            "hits_5xx": h5,
            "hits_3xx": h3,
            "hits_noindex": hni,
            "hits_with_params": hp,
            "hits_static": hs,
            "pct_4xx": round(h4 / total * 100, 2) if total else 0,
            "pct_5xx": round(h5 / total * 100, 2) if total else 0,
            "pct_3xx": round(h3 / total * 100, 2) if total else 0,
            "pct_noindex": round(hni / total * 100, 2) if total else 0,
            "pct_with_params": round(hp / total * 100, 2) if total else 0,
            "pct_static": round(hs / total * 100, 2) if total else 0,
            "waste_pct": round((h4 + h5 + h3 + hni) / total * 100, 2) if total else 0,
        }

        timeline = _cursor_dicts(
            conn.execute(
                """
                SELECT date::VARCHAR AS day, COUNT(*) AS hits
                FROM log_hits
                WHERE bot_family = ?
                GROUP BY day
                ORDER BY day
                """,
                (bot_family,),
            )
        )

        freq_row = conn.execute(
            """
            WITH per_url AS (
                SELECT url_path, COUNT(DISTINCT date) AS days
                FROM log_hits
                WHERE bot_family = ?
                GROUP BY url_path
            )
            SELECT
                SUM(CASE WHEN days >= 24 THEN 1 ELSE 0 END) AS bucket_24p,
                SUM(CASE WHEN days BETWEEN 15 AND 23 THEN 1 ELSE 0 END) AS bucket_15_23,
                SUM(CASE WHEN days BETWEEN 8 AND 14 THEN 1 ELSE 0 END) AS bucket_8_14,
                SUM(CASE WHEN days BETWEEN 1 AND 7 THEN 1 ELSE 0 END) AS bucket_1_7
            FROM per_url
            """,
            (bot_family,),
        ).fetchone()
        b24, b15, b8, b1 = freq_row if freq_row else (0, 0, 0, 0)
        frequency = {
            "bucket_24_plus": int(b24 or 0),
            "bucket_15_to_23": int(b15 or 0),
            "bucket_8_to_14": int(b8 or 0),
            "bucket_1_to_7": int(b1 or 0),
        }

        top_urls = _cursor_dicts(
            conn.execute(
                """
                SELECT
                    url_path,
                    COUNT(*) AS hits,
                    COUNT(DISTINCT date) AS days_crawled,
                    MAX(ts)::VARCHAR AS last_seen,
                    ANY_VALUE(page_template) AS template,
                    ANY_VALUE(page_indexable) AS indexable
                FROM log_hits
                WHERE bot_family = ?
                GROUP BY url_path
                ORDER BY hits DESC, url_path ASC
                LIMIT ?
                """,
                (bot_family, top_limit),
            )
        )
    return {
        "bots": bots,
        "waste": waste,
        "timeline": timeline,
        "frequency": frequency,
        "top_urls": top_urls,
    }


def hits_timeline(
    session_id: str,
    *,
    bot_family: str | None = None,
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
) -> list[dict[str, Any]]:
    """Timeline jour par jour des hits (filtrable par bot)."""
    if not db_exists(session_id):
        return []
    where_parts: list[str] = []
    params: list[Any] = []
    if bot_family:
        where_parts.append("bot_family = ?")
        params.append(bot_family)
    if filters_clause:
        where_parts.append(filters_clause)
        params.extend(filters_params or [])
    where = f"WHERE {' AND '.join(where_parts)}" if where_parts else ""
    with timed_query(label="hits_timeline", session_id=session_id):
        return query_dict(
            session_id,
            f"""
            SELECT date::VARCHAR AS day, COUNT(*) AS hits
            FROM log_hits
            {where}
            GROUP BY day
            ORDER BY day
            """,  # noqa: S608 — `where` est une chaîne littérale figée, pas un input user
            tuple(params),
        )


def status_code_distribution(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
) -> dict[str, int]:
    """Répartition des codes HTTP pour un bot donné."""
    if not db_exists(session_id):
        return {}
    extra_where = f" AND {filters_clause}" if filters_clause else ""
    rows = query(
        session_id,
        f"""
        SELECT status, COUNT(*) AS n
        FROM log_hits
        WHERE bot_family = ?
        {extra_where}
        GROUP BY status
        ORDER BY status
        """,  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        (bot_family, *(filters_params or [])),
    )
    return {str(s): int(n) for s, n in rows}


def crawl_waste_breakdown(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
) -> dict[str, Any]:
    """Décomposition du gaspillage de budget crawl."""
    if not db_exists(session_id):
        return {}
    extra_where = f" AND {filters_clause}" if filters_clause else ""
    rows = query(
        session_id,
        f"""
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN status >= 400 AND status < 500 THEN 1 ELSE 0 END) AS hits_4xx,
            SUM(CASE WHEN status >= 500 THEN 1 ELSE 0 END) AS hits_5xx,
            SUM(CASE WHEN status >= 300 AND status < 400 THEN 1 ELSE 0 END) AS hits_3xx,
            SUM(CASE WHEN page_indexable IS FALSE THEN 1 ELSE 0 END) AS hits_noindex,
            SUM(CASE WHEN url_query <> '' THEN 1 ELSE 0 END) AS hits_with_params,
            SUM(CASE WHEN url_path LIKE '%.js' OR url_path LIKE '%.css'
                          OR url_path LIKE '%.woff%' OR url_path LIKE '%.ttf'
                          OR url_path LIKE '%.png' OR url_path LIKE '%.jpg'
                          OR url_path LIKE '%.svg' OR url_path LIKE '%.gif'
                     THEN 1 ELSE 0 END) AS hits_static
        FROM log_hits
        WHERE bot_family = ?
        {extra_where}
        """,  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        (bot_family, *(filters_params or [])),
    )
    if not rows:
        return {}
    total, h4, h5, h3, hni, hp, hs = rows[0]
    total = int(total or 0)
    if total == 0:
        return {"total": 0}
    return {
        "total": total,
        "hits_4xx": int(h4 or 0),
        "hits_5xx": int(h5 or 0),
        "hits_3xx": int(h3 or 0),
        "hits_noindex": int(hni or 0),
        "hits_with_params": int(hp or 0),
        "hits_static": int(hs or 0),
        "pct_4xx": round((h4 or 0) / total * 100, 2),
        "pct_5xx": round((h5 or 0) / total * 100, 2),
        "pct_3xx": round((h3 or 0) / total * 100, 2),
        "pct_noindex": round((hni or 0) / total * 100, 2),
        "pct_with_params": round((hp or 0) / total * 100, 2),
        "pct_static": round((hs or 0) / total * 100, 2),
        "waste_pct": round(((h4 or 0) + (h5 or 0) + (h3 or 0) + (hni or 0)) / total * 100, 2),
    }


def top_crawled_urls(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    limit: int = 50,
    offset: int = 0,
    sort_field: str = "hits",
    sort_dir: str = "desc",
    url_filters_clause: str = "",
    url_filters_params: list[Any] | None = None,
) -> list[dict[str, Any]]:
    """URLs les plus crawlées par le bot.

    T-B-18 : `offset` + `sort_field/sort_dir` ajoutés. Les valeurs sont
    déjà whitelisted en amont (api/_pagination.py), donc concaténation
    SQL safe.
    T-B-29 : filtres URL optionnels ajoutés (clause SQL pré-construite +
    params, voir api/_filters.py).
    """
    if not db_exists(session_id):
        return []
    direction = "ASC" if sort_dir == "asc" else "DESC"
    extra_where = f" AND {url_filters_clause}" if url_filters_clause else ""
    sql = (
        """
        SELECT
            url_path,
            COUNT(*) AS hits,
            COUNT(DISTINCT date) AS days_crawled,
            MAX(ts)::VARCHAR AS last_seen,
            ANY_VALUE(page_template) AS template,
            ANY_VALUE(page_indexable) AS indexable
        FROM log_hits
        WHERE bot_family = ?
        """
        + extra_where
        + """
        GROUP BY url_path
        ORDER BY """
        + sort_field
        + " "
        + direction
        + ", url_path ASC"
        + """
        LIMIT ? OFFSET ?
        """
    )
    params: tuple[Any, ...] = (
        bot_family,
        *(url_filters_params or []),
        limit,
        offset,
    )
    return query_dict(session_id, sql, params)


def active_pages_segmented_summary(
    session_id: str,
    *,
    status: str = "active",
    bot_family: str | None = None,
    limit: int = 100,
    offset: int = 0,
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
) -> list[dict[str, Any]]:
    """Active/inactive URLs constrained to a filtered URL scope."""
    if not db_exists(session_id):
        return []
    if status not in ("active", "inactive"):
        status = "active"

    seo_clause, seo_params = _seo_referer_clause()
    bot_filter = ""
    bot_params: list[Any] = []
    if bot_family is not None:
        bot_filter = "AND bot_family = ?"
        bot_params.append(bot_family)
    scoped_filter = f"AND {filters_clause}" if filters_clause else ""
    scoped_params = [*bot_params, *(filters_params or [])]

    if status == "active":
        sql = f"""
            WITH scoped_urls AS (
                SELECT DISTINCT url_path
                FROM log_hits
                WHERE 1 = 1
                  {bot_filter}
                  {scoped_filter}
            ),
            seo_hits AS (
                SELECT
                    url_path,
                    COUNT(*) AS seo_hits,
                    MAX(ts)::VARCHAR AS last_seen
                FROM log_hits
                WHERE referer IS NOT NULL AND referer <> ''
                  AND {seo_clause}
                GROUP BY url_path
            )
            SELECT
                s.url_path,
                s.seo_hits,
                s.last_seen
            FROM seo_hits s
            INNER JOIN scoped_urls u ON u.url_path = s.url_path
            ORDER BY s.seo_hits DESC
            LIMIT ? OFFSET ?
        """  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        params = (*scoped_params, *seo_params, limit, offset)
    else:
        sql = f"""
            WITH bot_hits AS (
                SELECT url_path, COUNT(*) AS hits
                FROM log_hits
                WHERE bot_family != 'human' AND bot_family != 'unknown'
                  {bot_filter}
                  {scoped_filter}
                GROUP BY url_path
            ),
            seo_hits AS (
                SELECT DISTINCT url_path
                FROM log_hits
                WHERE referer IS NOT NULL AND referer <> ''
                  AND {seo_clause}
            )
            SELECT
                b.url_path AS url_path,
                b.hits AS bot_hits
            FROM bot_hits b
            WHERE NOT EXISTS (
                SELECT 1 FROM seo_hits s WHERE s.url_path = b.url_path
            )
            ORDER BY b.hits DESC
            LIMIT ? OFFSET ?
        """  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        params = (*scoped_params, *seo_params, limit, offset)

    return query_dict(session_id, sql, params)


def segment_summary(
    session_id: str,
    *,
    where_clause: str = "",
    where_params: list[Any] | None = None,
    top_templates_limit: int = 5,
) -> dict[str, Any]:
    """Synthese rapide pour un segment Explore.

    Le filtre arrive deja construit par l'API avec placeholders parametres.
    Cette fonction garde un seul scan pour les KPI, puis un scan groupe pour
    les templates afin d'alimenter une preview comparable aux outils SEO pro.
    """
    if not db_exists(session_id):
        return {}
    where = f"WHERE {where_clause}" if where_clause else ""
    params = tuple(where_params or [])
    with session_db_connection(session_id, read_only=True) as conn:
        row = conn.execute(
            f"""
            SELECT
                COUNT(*) AS total_hits,
                COUNT(DISTINCT url_path) AS unique_urls,
                COUNT(DISTINCT client_ip) AS unique_ips,
                SUM(CASE WHEN bot_family = 'googlebot' THEN 1 ELSE 0 END) AS googlebot_hits,
                ROUND(AVG(response_time_ms)::DOUBLE, 1) AS avg_response_ms,
                ROUND(quantile_cont(response_time_ms, 0.50)::DOUBLE, 1) AS p50_response_ms,
                ROUND(quantile_cont(response_time_ms, 0.95)::DOUBLE, 1) AS p95_response_ms,
                MIN(ts)::VARCHAR AS window_start,
                MAX(ts)::VARCHAR AS window_end,
                SUM(CASE WHEN status >= 200 AND status < 300 THEN 1 ELSE 0 END) AS http_2xx,
                SUM(CASE WHEN status >= 300 AND status < 400 THEN 1 ELSE 0 END) AS http_3xx,
                SUM(CASE WHEN status >= 400 AND status < 500 THEN 1 ELSE 0 END) AS http_4xx,
                SUM(CASE WHEN status >= 500 AND status < 600 THEN 1 ELSE 0 END) AS http_5xx,
                SUM(CASE WHEN status < 200 OR status >= 600 THEN 1 ELSE 0 END) AS other
            FROM log_hits
            {where}
            """,  # noqa: S608 - where_clause is assembled from whitelisted fragments.
            params,
        ).fetchone()
        top_rows = _cursor_dicts(
            conn.execute(
                f"""
                SELECT
                    COALESCE(page_template, '__unknown__') AS template,
                    COUNT(*) AS hits,
                    COUNT(DISTINCT url_path) AS urls,
                    ROUND(AVG(response_time_ms)::DOUBLE, 1) AS avg_ttfb_ms
                FROM log_hits
                {where}
                GROUP BY template
                ORDER BY hits DESC, template ASC
                LIMIT ?
                """,  # noqa: S608 - where_clause is assembled from whitelisted fragments.
                (*params, top_templates_limit),
            )
        )
    if row is None:
        return {}
    return {
        "total_hits": int(row[0] or 0),
        "unique_urls": int(row[1] or 0),
        "unique_ips": int(row[2] or 0),
        "googlebot_hits": int(row[3] or 0),
        "avg_response_ms": row[4],
        "p50_response_ms": row[5],
        "p95_response_ms": row[6],
        "window_start": row[7],
        "window_end": row[8],
        "status": {
            "http_2xx": int(row[9] or 0),
            "http_3xx": int(row[10] or 0),
            "http_4xx": int(row[11] or 0),
            "http_5xx": int(row[12] or 0),
            "other": int(row[13] or 0),
        },
        "top_templates": top_rows,
    }


def top_crawled_urls_page(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    limit: int = 50,
    offset: int = 0,
    sort_field: str = "hits",
    sort_dir: str = "desc",
    url_filters_clause: str = "",
    url_filters_params: list[Any] | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Version paginee mono-requete de :func:`top_crawled_urls`.

    Retourne ``(items, total)`` sans faire un second scan pour le total.
    """
    if not db_exists(session_id):
        return [], 0
    direction = "ASC" if sort_dir == "asc" else "DESC"
    extra_where = f" AND {url_filters_clause}" if url_filters_clause else ""
    sql = f"""
        WITH grouped AS (
            SELECT
                url_path,
                COUNT(*) AS hits,
                COUNT(DISTINCT date) AS days_crawled,
                MAX(ts)::VARCHAR AS last_seen,
                ANY_VALUE(page_template) AS template,
                ANY_VALUE(page_indexable) AS indexable
            FROM log_hits
            WHERE bot_family = ?
            {extra_where}
            GROUP BY url_path
        ),
        total AS (
            SELECT COUNT(*) AS total_count FROM grouped
        ),
        page AS (
            SELECT *
            FROM grouped
            ORDER BY {sort_field} {direction}, url_path ASC
            LIMIT ? OFFSET ?
        )
        SELECT
            page.url_path,
            page.hits,
            page.days_crawled,
            page.last_seen,
            page.template,
            page.indexable,
            total.total_count
        FROM total
        LEFT JOIN page ON TRUE
        """  # noqa: S608 - sort/order and filters are whitelisted upstream.
    params: tuple[Any, ...] = (
        bot_family,
        *(url_filters_params or []),
        limit,
        offset,
    )
    with timed_query(label="top_crawled_urls_page", session_id=session_id):
        rows = query_dict(session_id, sql, params)
    if not rows:
        return [], 0
    total = int(rows[0].get("total_count") or 0)
    items: list[dict[str, Any]] = []
    for row in rows:
        if row.get("url_path") is None:
            continue
        item = dict(row)
        item.pop("total_count", None)
        items.append(item)
    return items, total


def count_top_crawled_urls(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    url_filters_clause: str = "",
    url_filters_params: list[Any] | None = None,
) -> int:
    """T-B-18 — total distinct URLs crawlées par le bot.

    T-B-29 : compatible filtres URL (cf. top_crawled_urls).
    """
    if not db_exists(session_id):
        return 0
    extra_where = f" AND {url_filters_clause}" if url_filters_clause else ""
    # url_filters_clause = SQL pre-bati par api/_filters.py avec uniquement
    # des `?` placeholders et le nom de colonne whitelisté (`url_path`),
    # donc pas d'injection.
    sql_head = """
        SELECT COUNT(DISTINCT url_path)
        FROM log_hits
        WHERE bot_family = ?
        """
    sql = sql_head + extra_where
    params: tuple[Any, ...] = (bot_family, *(url_filters_params or []))
    rows = query(session_id, sql, params)
    return int(rows[0][0]) if rows else 0


def crawl_frequency_distribution(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
) -> dict[str, int]:
    """Distribution en buckets : URL crawlée ≥24j/30, 15-23, 8-14, 1-7, 0."""
    if not db_exists(session_id):
        return {}
    # Compte en jours, sur la fenêtre disponible
    extra_where = f" AND {filters_clause}" if filters_clause else ""
    rows = query(
        session_id,
        f"""
        WITH per_url AS (
            SELECT url_path, COUNT(DISTINCT date) AS days
            FROM log_hits
            WHERE bot_family = ?
            {extra_where}
            GROUP BY url_path
        )
        SELECT
            SUM(CASE WHEN days >= 24 THEN 1 ELSE 0 END) AS bucket_24p,
            SUM(CASE WHEN days BETWEEN 15 AND 23 THEN 1 ELSE 0 END) AS bucket_15_23,
            SUM(CASE WHEN days BETWEEN 8 AND 14 THEN 1 ELSE 0 END) AS bucket_8_14,
            SUM(CASE WHEN days BETWEEN 1 AND 7 THEN 1 ELSE 0 END) AS bucket_1_7
        FROM per_url
        """,  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        (bot_family, *(filters_params or [])),
    )
    if not rows:
        return {}
    b24, b15, b8, b1 = rows[0]
    return {
        "bucket_24_plus": int(b24 or 0),
        "bucket_15_to_23": int(b15 or 0),
        "bucket_8_to_14": int(b8 or 0),
        "bucket_1_to_7": int(b1 or 0),
    }


def avg_ttfb_by_bot(session_id: str) -> list[dict[str, Any]]:
    """Avg + p95 TTFB par bot family."""
    if not db_exists(session_id):
        return []
    return query_dict(
        session_id,
        """
        SELECT
            bot_family,
            ROUND(AVG(response_time_ms)::DOUBLE, 1) AS avg_ms,
            quantile_cont(response_time_ms, 0.5) AS p50_ms,
            quantile_cont(response_time_ms, 0.95) AS p95_ms,
            COUNT(*) AS hits
        FROM log_hits
        WHERE response_time_ms > 0
        GROUP BY bot_family
        ORDER BY hits DESC
        """,
    )


def orphan_pages(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    min_hits: int = 1,
    url_filters_clause: str = "",
    url_filters_params: list[Any] | None = None,
) -> list[dict[str, Any]]:
    """URLs hit Googlebot mais absentes du crawl (page_template IS NULL)."""
    if not db_exists(session_id):
        return []
    extra_where = f" AND {url_filters_clause}" if url_filters_clause else ""
    sql = (
        """
        SELECT
            url_path,
            COUNT(*) AS hits,
            MIN(ts)::VARCHAR AS first_seen,
            MAX(ts)::VARCHAR AS last_seen
        FROM log_hits
        WHERE bot_family = ?
          AND page_template IS NULL
          AND status BETWEEN 200 AND 299
        """
        + extra_where
        + """
        GROUP BY url_path
        HAVING COUNT(*) >= ?
        ORDER BY hits DESC
        LIMIT 200
        """
    )
    params: tuple[Any, ...] = (bot_family, *(url_filters_params or []), min_hits)
    return query_dict(session_id, sql, params)


def stale_pages(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    min_days_silent: int = 30,
    url_filters_clause: str = "",
    url_filters_params: list[Any] | None = None,
) -> list[dict[str, Any]]:
    """URLs présentes en crawl mais sans hit Googlebot depuis N jours.

    Implémentation simple : on ne sait pas exclure les URLs qui n'ont
    jamais été crawlées, donc V1 retourne les URLs avec ≥1 hit dans la
    fenêtre mais pas d'hit récent.
    """
    if not db_exists(session_id):
        return []
    extra_where = f" AND {url_filters_clause}" if url_filters_clause else ""
    # url_filters_clause whitelisté (cf. api/_filters.py).
    sql_head = """
        WITH session_max AS (
            SELECT MAX(ts) AS max_ts FROM log_hits
        )
        SELECT
            url_path,
            ANY_VALUE(page_template) AS template,
            COUNT(*) AS total_hits,
            MAX(ts)::VARCHAR AS last_seen,
            DATE_DIFF('day', MAX(ts), ANY_VALUE(session_max.max_ts)) AS days_since
        FROM log_hits
        CROSS JOIN session_max
        WHERE bot_family = ?
          AND page_template IS NOT NULL
        """
    sql_tail = """
        GROUP BY url_path
        HAVING days_since >= ?
        ORDER BY days_since DESC
        LIMIT 200
        """
    sql = sql_head + extra_where + sql_tail
    params: tuple[Any, ...] = (
        bot_family,
        *(url_filters_params or []),
        min_days_silent,
    )
    return query_dict(session_id, sql, params)


def hits_by_template(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    url_filters_clause: str = "",
    url_filters_params: list[Any] | None = None,
) -> list[dict[str, Any]]:
    """Répartition du budget crawl par template."""
    if not db_exists(session_id):
        return []
    extra_where = f" AND {url_filters_clause}" if url_filters_clause else ""
    sql = (
        """
        SELECT
            COALESCE(page_template, '__unknown__') AS template,
            COUNT(*) AS hits,
            COUNT(DISTINCT url_path) AS urls,
            ROUND(AVG(response_time_ms)::DOUBLE, 1) AS avg_ttfb_ms
        FROM log_hits
        WHERE bot_family = ?
        """
        + extra_where
        + """
        GROUP BY template
        ORDER BY hits DESC
        """
    )
    params: tuple[Any, ...] = (bot_family, *(url_filters_params or []))
    with timed_query(label="hits_by_template", session_id=session_id):
        return query_dict(session_id, sql, params)


def mobile_first_ratio(session_id: str) -> dict[str, Any]:
    """Ratio Googlebot Mobile vs Desktop sur les hits HTML."""
    if not db_exists(session_id):
        return {}
    rows = query(
        session_id,
        """
        SELECT
            SUM(CASE WHEN bot_subtype = 'smartphone' THEN 1 ELSE 0 END) AS mobile,
            SUM(CASE WHEN bot_subtype = 'desktop' THEN 1 ELSE 0 END) AS desktop
        FROM log_hits
        WHERE bot_family = 'googlebot'
          AND url_path NOT LIKE '%.css' AND url_path NOT LIKE '%.js'
          AND url_path NOT LIKE '%.png' AND url_path NOT LIKE '%.jpg'
          AND url_path NOT LIKE '%.svg' AND url_path NOT LIKE '%.woff%'
        """,
    )
    if not rows:
        return {}
    m, d = rows[0]
    m = int(m or 0)
    d = int(d or 0)
    total = m + d
    return {
        "mobile_hits": m,
        "desktop_hits": d,
        "total_html_hits": total,
        "mobile_pct": round(m / total * 100, 1) if total else 0,
        "desktop_pct": round(d / total * 100, 1) if total else 0,
    }


def sample_hits(
    session_id: str,
    *,
    bot_family: str | None = None,
    status_min: int | None = None,
    status_max: int | None = None,
    url_glob: str | None = None,
    url_filters_clause: str = "",
    url_filters_params: list[Any] | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """T-B-24 — échantillon de hits bruts (debug).

    `url_glob` (legacy, accepte les wildcards SQL `%` et `_`) cohabite
    avec les filtres T-B-29 (`url_filters_clause/params`).
    Le caller (api/sessions.py) plafonne `limit` à 1000.
    """
    if not db_exists(session_id):
        return []

    where: list[str] = []
    params: list[Any] = []
    if bot_family is not None:
        where.append("bot_family = ?")
        params.append(bot_family)
    if status_min is not None:
        where.append("status >= ?")
        params.append(status_min)
    if status_max is not None:
        where.append("status <= ?")
        params.append(status_max)
    if url_glob is not None:
        where.append("url_path LIKE ?")
        params.append(url_glob)
    if url_filters_clause:
        where.append(url_filters_clause)
        params.extend(url_filters_params or [])
    where_clause = ("WHERE " + " AND ".join(where)) if where else ""

    sql = (
        """
        SELECT
            ts::VARCHAR AS ts,
            method,
            url_path,
            url_query,
            status,
            response_time_ms,
            bytes_sent,
            client_ip,
            user_agent,
            bot_family,
            bot_subtype,
            bot_verified,
            bot_spoofed,
            bot_verification,
            bot_verification_reason,
            bot_verification_source
        FROM log_hits
        """
        + where_clause
        + """
        ORDER BY ts DESC
        LIMIT ?
        """
    )
    params.append(limit)
    with timed_query(label="sample_hits", session_id=session_id):
        return query_dict(session_id, sql, tuple(params))


# ---------------------------------------------------------------------------
# T-B-31 — time-to-discover
# ---------------------------------------------------------------------------


def time_to_discover(
    session_id: str,
    *,
    bot_family: str = "googlebot",
) -> dict[str, Any]:
    """Pour chaque URL sitemap, calcule la latence ``first_hit - lastmod``.

    Si pas de ``lastmod`` ou pas de hit, l'URL est ignorée. Output :

    - ``per_url`` : top 50 URLs avec ``url_path`` + ``ttd_days``,
    - ``buckets`` : distribution {<1j, 1-3j, 3-7j, 7-30j, >30j},
    - ``median_days`` : nearest-rank,
    - ``count`` : nombre d'URLs avec TTD calculable.
    """
    if not db_exists(session_id):
        return {}
    rows = query(
        session_id,
        """
        WITH first_hit AS (
            SELECT url_path, MIN(ts) AS first_seen
            FROM log_hits
            WHERE bot_family = ?
            GROUP BY url_path
        )
        SELECT
            s.url_path,
            DATE_DIFF('day', s.lastmod, fh.first_seen) AS ttd_days
        FROM sitemap_urls s
        JOIN first_hit fh ON fh.url_path = s.url_path
        WHERE s.lastmod IS NOT NULL
        ORDER BY ttd_days DESC
        """,
        (bot_family,),
    )
    if not rows:
        return {
            "per_url": [],
            "buckets": {
                "lt_1d": 0,
                "1_to_3d": 0,
                "3_to_7d": 0,
                "7_to_30d": 0,
                "gt_30d": 0,
            },
            "median_days": None,
            "count": 0,
        }

    buckets = {"lt_1d": 0, "1_to_3d": 0, "3_to_7d": 0, "7_to_30d": 0, "gt_30d": 0}
    days_list: list[int] = []
    per_url: list[dict[str, Any]] = []
    for url_path, ttd in rows:
        d = int(ttd or 0)
        days_list.append(d)
        if d < 1:
            buckets["lt_1d"] += 1
        elif d < 3:
            buckets["1_to_3d"] += 1
        elif d < 7:
            buckets["3_to_7d"] += 1
        elif d < 30:
            buckets["7_to_30d"] += 1
        else:
            buckets["gt_30d"] += 1
        if len(per_url) < 50:
            per_url.append({"url_path": url_path, "ttd_days": d})

    sorted_days = sorted(days_list)
    n = len(sorted_days)
    median = sorted_days[n // 2] if n else None  # nearest-rank

    return {
        "per_url": per_url,
        "buckets": buckets,
        "median_days": median,
        "count": n,
    }


# ---------------------------------------------------------------------------
# T-B-36 — sitemap-lag (URLs sitemap récentes mais 0 hit)
# ---------------------------------------------------------------------------


def sitemap_lag(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    limit: int = 200,
) -> list[dict[str, Any]]:
    """URLs avec ``lastmod`` mais 0 hit du bot. Tri par lag décroissant."""
    if not db_exists(session_id):
        return []
    return query_dict(
        session_id,
        """
        SELECT
            s.url_path,
            s.lastmod::VARCHAR AS lastmod,
            DATE_DIFF('day', s.lastmod, CURRENT_TIMESTAMP) AS lag_days
        FROM sitemap_urls s
        WHERE s.lastmod IS NOT NULL
          AND NOT EXISTS (
            SELECT 1 FROM log_hits h
            WHERE h.bot_family = ?
              AND h.url_path = s.url_path
          )
        ORDER BY lag_days DESC
        LIMIT ?
        """,
        (bot_family, limit),
    )


# ---------------------------------------------------------------------------
# T-B-32 — status codes timeline
# ---------------------------------------------------------------------------


def status_codes_timeline(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    bucket: str = "day",
    url_filters_clause: str = "",
    url_filters_params: list[Any] | None = None,
) -> list[dict[str, Any]]:
    """Pivot date(/heure) x status code regroupé par 2xx/3xx/4xx/5xx.

    `bucket` ∈ ``{"day", "hour"}``. Sur granularité jour, ``bucket_ts`` =
    ``YYYY-MM-DD``. Sur heure, ``YYYY-MM-DDTHH:00``.

    Retourne une liste de dicts ``{bucket_ts, http_2xx, http_3xx,
    http_4xx, http_5xx, total}``.
    """
    if not db_exists(session_id):
        return []
    if bucket not in ("day", "hour"):
        bucket = "day"
    extra_where = f" AND {url_filters_clause}" if url_filters_clause else ""
    # `ts_expr` est strictement "day"/"hour" whitelisté ci-dessus.
    if bucket == "day":
        ts_expr = "date::VARCHAR"
    else:
        ts_expr = "strftime(date_trunc('hour', ts), '%Y-%m-%dT%H:00')"
    sql_head = (
        "SELECT "
        + ts_expr
        + " AS bucket_ts, "
        + "SUM(CASE WHEN status >= 200 AND status < 300 THEN 1 ELSE 0 END) AS http_2xx, "
        + "SUM(CASE WHEN status >= 300 AND status < 400 THEN 1 ELSE 0 END) AS http_3xx, "
        + "SUM(CASE WHEN status >= 400 AND status < 500 THEN 1 ELSE 0 END) AS http_4xx, "
        + "SUM(CASE WHEN status >= 500 THEN 1 ELSE 0 END) AS http_5xx, "
        + "COUNT(*) AS total "
        + "FROM log_hits "
        + "WHERE bot_family = ? "
    )
    sql_tail = " GROUP BY bucket_ts ORDER BY bucket_ts"
    sql = sql_head + extra_where + sql_tail
    params: tuple[Any, ...] = (bot_family, *(url_filters_params or []))
    return query_dict(session_id, sql, params)


# ---------------------------------------------------------------------------
# T-B-28 — sitemap x logs cross
# ---------------------------------------------------------------------------


def diff_top_urls(
    session_id: str,
    *,
    template: str | None,
    dimension: str,
    from_a: str,
    to_a: str,
    from_b: str,
    to_b: str,
    bot_family: str = "googlebot",
    limit: int = 50,
) -> list[dict[str, Any]]:
    """T-B-46 — top URLs delta entre 2 périodes.

    `dimension` ∈ ``{"hits", "status_5xx", "avg_ttfb"}``. Pour chaque URL
    présente au moins dans 1 des 2 fenêtres, calcule la valeur en A et B,
    delta absolu et pct, puis trie par delta_abs décroissant.
    """
    if not db_exists(session_id):
        return []
    if dimension not in ("hits", "status_5xx", "avg_ttfb"):
        raise ValueError(f"unknown dimension: {dimension}")

    if dimension == "hits":
        agg_expr = "COUNT(*)"
    elif dimension == "status_5xx":
        agg_expr = "SUM(CASE WHEN status >= 500 THEN 1 ELSE 0 END)"
    else:  # avg_ttfb
        agg_expr = "AVG(response_time_ms)"

    template_filter = ""
    template_params: tuple[Any, ...] = ()
    if template is not None:
        template_filter = " AND page_template = ?"
        template_params = (template,)

    sql = f"""
        WITH period_a AS (
            SELECT url_path, {agg_expr} AS val
            FROM log_hits
            WHERE bot_family = ?
              AND date >= ? AND date <= ?
              {template_filter}
            GROUP BY url_path
        ),
        period_b AS (
            SELECT url_path, {agg_expr} AS val
            FROM log_hits
            WHERE bot_family = ?
              AND date >= ? AND date <= ?
              {template_filter}
            GROUP BY url_path
        )
        SELECT
            COALESCE(a.url_path, b.url_path) AS url_path,
            COALESCE(a.val, 0)::DOUBLE AS val_a,
            COALESCE(b.val, 0)::DOUBLE AS val_b
        FROM period_a a
        FULL OUTER JOIN period_b b ON a.url_path = b.url_path
        ORDER BY ABS(COALESCE(b.val, 0) - COALESCE(a.val, 0)) DESC
        LIMIT ?
    """  # noqa: S608 — agg_expr / template_filter whitelist Python

    params: tuple[Any, ...] = (
        bot_family,
        from_a,
        to_a,
        *template_params,
        bot_family,
        from_b,
        to_b,
        *template_params,
        limit,
    )
    rows = query_dict(session_id, sql, params)
    out: list[dict[str, Any]] = []
    for r in rows:
        a = float(r["val_a"] or 0.0)
        b = float(r["val_b"] or 0.0)
        delta_abs = b - a
        delta_pct: float | None = None
        if a > 0:
            delta_pct = round((b - a) / a * 100, 2)
        out.append(
            {
                "url_path": r["url_path"],
                "value_a": round(a, 2),
                "value_b": round(b, 2),
                "delta_abs": round(delta_abs, 2),
                "delta_pct": delta_pct,
            }
        )
    return out


def pages_at_desindex_risk(
    session_id: str,
    *,
    days_threshold: int = 130,
    bot_family: str = "googlebot",
    limit: int = 200,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """EXT-1 — règle des 130 jours : URLs à risque de désindexation.

    Pour chaque URL hit par ``bot_family`` au moins 1 fois, calcule
    ``days_silent = max(ts_session) - max(ts_url)`` et retourne celles
    où ``days_silent > days_threshold``.

    Output trié par ``days_silent`` desc.
    """
    if not db_exists(session_id):
        return []
    return query_dict(
        session_id,
        """
        WITH session_max AS (
            SELECT MAX(ts) AS max_ts FROM log_hits
        ),
        per_url AS (
            SELECT
                url_path,
                MAX(ts) AS last_seen,
                COUNT(*) AS total_hits
            FROM log_hits
            WHERE bot_family = ?
            GROUP BY url_path
        )
        SELECT
            url_path,
            last_seen::VARCHAR AS last_seen,
            total_hits,
            DATE_DIFF('day', last_seen, session_max.max_ts) AS days_silent
        FROM per_url
        CROSS JOIN session_max
        WHERE DATE_DIFF('day', last_seen, session_max.max_ts) > ?
        ORDER BY days_silent DESC
        LIMIT ? OFFSET ?
        """,
        (bot_family, days_threshold, limit, offset),
    )


def pages_at_desindex_risk_page(
    session_id: str,
    *,
    days_threshold: int = 130,
    bot_family: str = "googlebot",
    limit: int = 200,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    """Version paginee mono-requete de :func:`pages_at_desindex_risk`."""
    if not db_exists(session_id):
        return [], 0
    rows = query_dict(
        session_id,
        """
        WITH session_max AS (
            SELECT MAX(ts) AS max_ts FROM log_hits
        ),
        per_url AS (
            SELECT
                url_path,
                MAX(ts) AS last_seen,
                COUNT(*) AS total_hits
            FROM log_hits
            WHERE bot_family = ?
            GROUP BY url_path
        ),
        filtered AS (
            SELECT
                url_path,
                last_seen::VARCHAR AS last_seen,
                total_hits,
                DATE_DIFF('day', last_seen, session_max.max_ts) AS days_silent
            FROM per_url
            CROSS JOIN session_max
            WHERE DATE_DIFF('day', last_seen, session_max.max_ts) > ?
        ),
        total AS (
            SELECT COUNT(*) AS total_count FROM filtered
        ),
        page AS (
            SELECT *
            FROM filtered
            ORDER BY days_silent DESC, url_path ASC
            LIMIT ? OFFSET ?
        )
        SELECT
            page.url_path,
            page.last_seen,
            page.total_hits,
            page.days_silent,
            total.total_count
        FROM total
        LEFT JOIN page ON TRUE
        """,
        (bot_family, days_threshold, limit, offset),
    )
    if not rows:
        return [], 0
    total = int(rows[0].get("total_count") or 0)
    items: list[dict[str, Any]] = []
    for row in rows:
        if row.get("url_path") is None:
            continue
        item = dict(row)
        item.pop("total_count", None)
        items.append(item)
    return items, total


def count_pages_at_desindex_risk(
    session_id: str,
    *,
    days_threshold: int = 130,
    bot_family: str = "googlebot",
) -> int:
    """EXT-1 — total des URLs à risque (pour pagination)."""
    if not db_exists(session_id):
        return 0
    rows = query(
        session_id,
        """
        WITH session_max AS (
            SELECT MAX(ts) AS max_ts FROM log_hits
        ),
        per_url AS (
            SELECT url_path, MAX(ts) AS last_seen
            FROM log_hits
            WHERE bot_family = ?
            GROUP BY url_path
        )
        SELECT COUNT(*)
        FROM per_url
        CROSS JOIN session_max
        WHERE DATE_DIFF('day', last_seen, session_max.max_ts) > ?
        """,
        (bot_family, days_threshold),
    )
    return int(rows[0][0]) if rows else 0


# ---------------------------------------------------------------------------
# EXT-2 — code 304 isolation (cache hits proxy IA)
# ---------------------------------------------------------------------------


def cache_hits_summary(
    session_id: str,
    *,
    bot_family: str | None = None,
) -> dict[str, Any]:
    """EXT-2 — décompte des status=304 par famille de bot + timeline.

    Output : ``{by_family: [...], timeline: [...]}``. ``by_family`` items :
    ``{family, hits_304, pct_of_family}``. ``timeline`` : par jour, total
    hits 304 (filtré ou non par bot_family).
    """
    if not db_exists(session_id):
        return {"by_family": [], "timeline": []}

    by_family = query_dict(
        session_id,
        """
        SELECT
            bot_family AS family,
            SUM(CASE WHEN status = 304 THEN 1 ELSE 0 END) AS hits_304,
            COUNT(*) AS total
        FROM log_hits
        GROUP BY bot_family
        HAVING SUM(CASE WHEN status = 304 THEN 1 ELSE 0 END) > 0
        ORDER BY hits_304 DESC
        """,
    )
    rows_out: list[dict[str, Any]] = []
    for r in by_family:
        total = int(r["total"] or 0)
        h304 = int(r["hits_304"] or 0)
        rows_out.append(
            {
                "family": r["family"],
                "hits_304": h304,
                "pct_of_family": round(h304 / total * 100, 2) if total else 0.0,
            }
        )

    where = "WHERE status = 304"
    params: tuple[Any, ...] = ()
    if bot_family is not None:
        where += " AND bot_family = ?"
        params = (bot_family,)
    timeline = query_dict(
        session_id,
        f"""
        SELECT date::VARCHAR AS day, COUNT(*) AS hits_304
        FROM log_hits
        {where}
        GROUP BY day
        ORDER BY day
        """,  # noqa: S608 — `where` est figé localement
        params,
    )
    return {"by_family": rows_out, "timeline": timeline}


# ---------------------------------------------------------------------------
# EXT-3 — pages actives (SEO referer) vs inactives
# ---------------------------------------------------------------------------

# Pattern SQL LIKE pour détecter referer SEO. DuckDB ne supporte pas regexp_like
# par défaut (mais regexp_matches oui). On met les patterns en SQL pour
# qu'ils soient parametrisés.
_SEO_REFERER_PATTERNS: tuple[str, ...] = (
    r"^https?://(www\.)?google\.[a-z.]+/",
    r"bing\.com/search",
    r"duckduckgo\.com",
    r"^https?://(www\.)?yahoo\.[a-z.]+/search",
    r"^https?://(www\.)?yandex\.[a-z.]+/",
    r"^https?://(www\.)?baidu\.com",
)


def _seo_referer_clause() -> tuple[str, list[Any]]:
    """SQL clause + params : referer matche au moins 1 pattern SEO."""
    pieces = " OR ".join(["regexp_matches(referer, ?)"] * len(_SEO_REFERER_PATTERNS))
    return f"({pieces})", list(_SEO_REFERER_PATTERNS)


def active_pages_summary(
    session_id: str,
    *,
    status: str = "active",
    bot_family: str | None = None,
    limit: int = 100,
    offset: int = 0,
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
) -> list[dict[str, Any]]:
    """EXT-3 — URLs actives (>=1 referer SEO) vs inactives (>=1 hit bot, 0 SEO).

    `status` ∈ ``{"active", "inactive"}``. `bot_family` filtre les URLs
    bot-hittées (utile pour "inactive : Googlebot crawle mais 0 SEO").
    """
    if not db_exists(session_id):
        return []
    if status not in ("active", "inactive"):
        status = "active"

    seo_clause, seo_params = _seo_referer_clause()

    bot_filter = ""
    bot_params: list[Any] = []
    if bot_family is not None:
        bot_filter = "AND bot_family = ?"
        bot_params.append(bot_family)

    if status == "active":
        sql = f"""
            SELECT
                url_path,
                COUNT(*) AS seo_hits,
                MAX(ts)::VARCHAR AS last_seen
            FROM log_hits
            WHERE referer IS NOT NULL AND referer <> ''
              AND {seo_clause}
            GROUP BY url_path
            ORDER BY seo_hits DESC
            LIMIT ? OFFSET ?
        """  # noqa: S608 — clauses figees
        params = (*seo_params, limit, offset)
    else:
        sql = f"""
            WITH bot_hits AS (
                SELECT url_path, COUNT(*) AS hits
                FROM log_hits
                WHERE bot_family != 'human' AND bot_family != 'unknown'
                  {bot_filter}
                GROUP BY url_path
            ),
            seo_hits AS (
                SELECT DISTINCT url_path
                FROM log_hits
                WHERE referer IS NOT NULL AND referer <> ''
                  AND {seo_clause}
            )
            SELECT
                b.url_path AS url_path,
                b.hits AS bot_hits
            FROM bot_hits b
            WHERE NOT EXISTS (
                SELECT 1 FROM seo_hits s WHERE s.url_path = b.url_path
            )
            ORDER BY b.hits DESC
            LIMIT ? OFFSET ?
        """  # noqa: S608 — clauses figees
        params = (*bot_params, *seo_params, limit, offset)

    return query_dict(session_id, sql, params)


# ---------------------------------------------------------------------------
# EXT-6 — depth x frequency
# ---------------------------------------------------------------------------


def crawl_by_depth(
    session_id: str,
    *,
    bot_family: str = "googlebot",
    filters_clause: str = "",
    filters_params: list[Any] | None = None,
) -> dict[str, Any]:
    """EXT-6 — crawl frequency par bucket de profondeur.

    Output ``{rows, three_clicks_warning}``. Chaque row =
    ``{depth, urls, hits, avg_hits_per_url}``. Warning si depth >= 4 a
    < 30% du avg_hits_per_url de depth 0..3.
    """
    if not db_exists(session_id):
        return {"rows": [], "three_clicks_warning": False}
    extra_where = f" AND {filters_clause}" if filters_clause else ""
    rows = query_dict(
        session_id,
        f"""
        SELECT
            page_depth AS depth,
            COUNT(DISTINCT url_path) AS urls,
            COUNT(*) AS hits
        FROM log_hits
        WHERE bot_family = ? AND page_depth IS NOT NULL
        {extra_where}
        GROUP BY page_depth
        ORDER BY page_depth
        """,  # noqa: S608 - filters_clause is assembled from whitelisted fragments.
        (bot_family, *(filters_params or [])),
    )
    out: list[dict[str, Any]] = []
    for r in rows:
        urls = int(r["urls"] or 0)
        hits = int(r["hits"] or 0)
        out.append(
            {
                "depth": int(r["depth"]),
                "urls": urls,
                "hits": hits,
                "avg_hits_per_url": round(hits / urls, 2) if urls else 0.0,
            }
        )

    # 3-clicks rule check
    warning = False
    shallow = [r for r in out if r["depth"] < 4]
    deep = [r for r in out if r["depth"] >= 4]
    if shallow and deep:
        avg_shallow = sum(r["avg_hits_per_url"] for r in shallow) / len(shallow)
        avg_deep = sum(r["avg_hits_per_url"] for r in deep) / len(deep)
        if avg_shallow > 0 and avg_deep < avg_shallow * 0.3:
            warning = True

    return {"rows": out, "three_clicks_warning": warning}


# ---------------------------------------------------------------------------
# T-B-47 — heatmap horaire DOW x hour
# ---------------------------------------------------------------------------


def hits_heatmap(
    session_id: str,
    *,
    bot_family: str | None = None,
) -> list[dict[str, Any]]:
    """T-B-47 — pivot DOW (0=lundi..6=dimanche) x hour (0..23).

    Output : liste de ``{dow, hour, hits}`` pour les cellules non-zéro.
    """
    if not db_exists(session_id):
        return []
    where = ""
    params: tuple[Any, ...] = ()
    if bot_family is not None:
        where = "WHERE bot_family = ?"
        params = (bot_family,)
    # DuckDB : isodow renvoie 1=lundi..7=dimanche → on shift à 0..6
    return query_dict(
        session_id,
        f"""
        SELECT
            (isodow(ts) - 1) AS dow,
            hour,
            COUNT(*) AS hits
        FROM log_hits
        {where}
        GROUP BY dow, hour
        ORDER BY dow, hour
        """,  # noqa: S608 — where figé
        params,
    )


# ---------------------------------------------------------------------------
# T-B-48 — patterns parametres (decompose url_query)
# ---------------------------------------------------------------------------


def url_param_patterns(
    session_id: str,
    *,
    limit: int = 100,
    min_occurrences: int = 5,
) -> list[dict[str, Any]]:
    """T-B-48 — decompose url_query en cles + heuristique session-id.

    Pour chaque URL avec query non vide, on extrait les clés (séparateur ``&``,
    découpe sur ``=``). On agrège par "fingerprint" = signature triée des clés.

    Détection session-id : valeur > 16 chars ET entropie alphanumerique
    élevée → flag.

    Output : ``[{fingerprint, occurrences, sample_keys, looks_like_session}]``.
    """
    if not db_exists(session_id):
        return []
    rows = query(
        session_id,
        """
        SELECT url_query, COUNT(*) AS hits
        FROM log_hits
        WHERE url_query <> ''
        GROUP BY url_query
        """,
    )
    if not rows:
        return []

    by_fp: dict[str, dict[str, Any]] = {}
    for query_str, hits in rows:
        if not query_str:
            continue
        keys: list[str] = []
        looks_like_session = False
        for pair in str(query_str).split("&"):
            if "=" in pair:
                k, v = pair.split("=", 1)
                k = k.strip()
                if not k:
                    continue
                keys.append(k)
                # session-id heuristique : valeur >= 16 chars alphanumeric
                if len(v) >= 16 and any(c.isdigit() for c in v) and any(c.isalpha() for c in v):
                    looks_like_session = True
            else:
                k = pair.strip()
                if k:
                    keys.append(k)
        if not keys:
            continue
        fp = ",".join(sorted(set(keys)))
        entry = by_fp.setdefault(
            fp,
            {
                "fingerprint": fp,
                "occurrences": 0,
                "sample_keys": sorted(set(keys))[:10],
                "looks_like_session": False,
            },
        )
        entry["occurrences"] += int(hits)
        if looks_like_session:
            entry["looks_like_session"] = True

    out = [v for v in by_fp.values() if v["occurrences"] >= min_occurrences]
    out.sort(key=lambda x: -int(x["occurrences"]))
    return out[:limit]


def sitemap_coverage(
    session_id: str,
    *,
    bot_family: str = "googlebot",
) -> dict[str, Any]:
    """Croise `sitemap_urls` x `log_hits` et retourne 4 buckets.

    - ``in_sitemap_crawled`` : URLs présentes en sitemap ET hit ≥ 1 fois.
    - ``in_sitemap_not_crawled`` : URLs sitemap jamais hit par le bot.
    - ``crawled_not_in_sitemap`` : URLs hit (status 2xx) mais absentes du
      sitemap → orphelines confirmées.
    - ``error_status_in_sitemap`` : URLs sitemap dont le bot a vu un
      4xx/5xx au moins 1 fois.
    """
    if not db_exists(session_id):
        return {}

    rows = query(
        session_id,
        """
        WITH crawled AS (
            SELECT url_path, COUNT(*) AS hits,
                   SUM(CASE WHEN status BETWEEN 200 AND 299 THEN 1 ELSE 0 END) AS ok_hits,
                   SUM(CASE WHEN status >= 400 THEN 1 ELSE 0 END) AS err_hits
            FROM log_hits
            WHERE bot_family = ?
            GROUP BY url_path
        ),
        sitemap AS (
            SELECT DISTINCT url_path FROM sitemap_urls
        )
        SELECT
            (SELECT COUNT(*) FROM sitemap) AS sitemap_count,
            (SELECT COUNT(DISTINCT url_path) FROM crawled) AS crawled_count,
            (SELECT COUNT(*) FROM sitemap s
                WHERE EXISTS (SELECT 1 FROM crawled c WHERE c.url_path = s.url_path)
            ) AS in_sitemap_crawled,
            (SELECT COUNT(*) FROM sitemap s
                WHERE NOT EXISTS (SELECT 1 FROM crawled c WHERE c.url_path = s.url_path)
            ) AS in_sitemap_not_crawled,
            (SELECT COUNT(*) FROM crawled c
                WHERE c.ok_hits > 0
                  AND NOT EXISTS (SELECT 1 FROM sitemap s WHERE s.url_path = c.url_path)
            ) AS crawled_not_in_sitemap,
            (SELECT COUNT(*) FROM sitemap s
                WHERE EXISTS (
                    SELECT 1 FROM crawled c
                    WHERE c.url_path = s.url_path AND c.err_hits > 0
                )
            ) AS error_status_in_sitemap
        """,
        (bot_family,),
    )
    if not rows:
        return {}
    sm, cr, ic, inc, cni, esis = rows[0]
    sm = int(sm or 0)
    cr = int(cr or 0)
    ic = int(ic or 0)
    inc = int(inc or 0)
    cni = int(cni or 0)
    esis = int(esis or 0)
    coverage_pct = round((ic / sm) * 100, 2) if sm else 0.0
    return {
        "sitemap_url_count": sm,
        "crawled_url_count": cr,
        "in_sitemap_crawled": ic,
        "in_sitemap_not_crawled": inc,
        "crawled_not_in_sitemap": cni,
        "error_status_in_sitemap": esis,
        "coverage_pct": coverage_pct,
    }
