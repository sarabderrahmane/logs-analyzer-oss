"""Phase 6.3 — GET /sessions/{id}/coverage (complétude temporelle des logs)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from logs_analyzer.schema import LogHit
from logs_analyzer.storage import init_db, insert_hits, session_db_connection


def _hit(
    day: int,
    hour: int,
    path: str = "/x",
    host: str | None = None,
    minute: int = 30,
) -> LogHit:
    return LogHit(
        ts=datetime(2026, 4, day, hour, minute, 0, tzinfo=UTC),
        url_path=path,
        status=200,
        client_ip="66.249.66.1",
        user_agent="Mozilla/5.0 (compatible; Googlebot/2.1)",
        host=host,
    )


def _seed(client: TestClient, hits: list[LogHit]) -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "coverage", "site_url": "https://example.com"},
    )
    sid = str(res.json()["id"])
    init_db(sid)
    insert_hits(sid, hits)
    # Marque la session processed pour passer _ensure_processed.
    from logs_analyzer import metadata

    metadata.update_session(sid, status="processed")
    return sid


def _record_file(
    sid: str,
    *,
    file_name: str,
    window_end: datetime,
    ingested_at: datetime,
    parsed_hits: int = 100,
    status: str = "processed",
) -> None:
    with session_db_connection(sid) as conn:
        conn.execute(
            "INSERT INTO ingest_files (id, file_name, ingested_at, window_end, "
            "parsed_hits, status) VALUES (?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), file_name, ingested_at, window_end, parsed_hits, status),
        )


def test_arrival_lag_measures_ingestion_delay(client: TestClient) -> None:
    """Phase 6.3 étape 4 — retard d'arrivée par fichier ingéré."""
    sid = _seed(client, [_hit(10, 9), _hit(11, 9), _hit(12, 9)])
    # Fichier A : dernier événement 11 avril 00:00, ingéré 2 h plus tard.
    _record_file(
        sid,
        file_name="access-a.log",
        window_end=datetime(2026, 4, 11, 0, 0, 0),
        ingested_at=datetime(2026, 4, 11, 2, 0, 0),
    )
    # Fichier B : dernier événement 12 avril 00:00, ingéré 48 h plus tard
    # (au-delà du seuil 24 h → « en retard »).
    _record_file(
        sid,
        file_name="access-b.log",
        window_end=datetime(2026, 4, 12, 0, 0, 0),
        ingested_at=datetime(2026, 4, 14, 0, 0, 0),
    )

    body = client.get(f"/api/v1/sessions/{sid}/coverage").json()
    lag = body["arrival_lag"]
    assert lag is not None
    assert lag["files_measured"] == 2
    assert lag["max_lag_hours"] == 48.0
    assert lag["median_lag_hours"] == 25.0
    assert lag["late_threshold_hours"] == 24
    assert lag["late_files"] == 1
    assert lag["late_pct"] == 50.0
    assert lag["most_recent_event"].startswith("2026-04-12")
    # Fichiers listés, le plus récemment ingéré en premier.
    assert [f["file_name"] for f in lag["files"]] == ["access-b.log", "access-a.log"]
    assert lag["files"][0]["lag_hours"] == 48.0


def test_arrival_lag_absent_without_ingest_files(client: TestClient) -> None:
    """Sans fichier ingéré exploitable (seed direct), le retard est None."""
    sid = _seed(client, [_hit(10, 9), _hit(10, 10)])
    body = client.get(f"/api/v1/sessions/{sid}/coverage").json()
    assert body["arrival_lag"] is None


def _record_format_file(
    sid: str,
    *,
    file_name: str,
    detected_format: str,
    total_lines: int,
    rejected_lines: int,
    parsed_hits: int = 100,
) -> None:
    with session_db_connection(sid) as conn:
        conn.execute(
            "INSERT INTO ingest_files (id, file_name, ingested_at, detected_format, "
            "total_lines, rejected_lines, parsed_hits, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 'processed')",
            (
                str(uuid.uuid4()),
                file_name,
                datetime(2026, 4, 11, 12, 0, 0),
                detected_format,
                total_lines,
                rejected_lines,
                parsed_hits,
            ),
        )


def test_format_drift_detects_multiple_formats_and_rejections(client: TestClient) -> None:
    """Phase 6.3 étape 5 — plusieurs formats + fichier à rejet élevé."""
    sid = _seed(client, [_hit(10, 9), _hit(11, 9)])
    _record_format_file(
        sid, file_name="a.log", detected_format="combined", total_lines=1000, rejected_lines=2
    )
    # Deuxième format + rejet massif (30 %) : le format a dérivé.
    _record_format_file(
        sid, file_name="b.log", detected_format="json", total_lines=1000, rejected_lines=300
    )

    body = client.get(f"/api/v1/sessions/{sid}/coverage").json()
    drift = body["format_drift"]
    assert drift is not None
    assert drift["multiple_formats"] is True
    assert {f["detected_format"] for f in drift["formats"]} == {"combined", "json"}
    assert len(drift["high_rejection_files"]) == 1
    assert drift["high_rejection_files"][0]["file_name"] == "b.log"
    assert drift["high_rejection_files"][0]["rejected_pct"] == 30.0
    assert drift["overall_rejected_pct"] == round(100.0 * 302 / 2000, 2)


def test_format_drift_single_clean_format(client: TestClient) -> None:
    """Un seul format, peu de rejets : pas de dérive signalée."""
    sid = _seed(client, [_hit(10, 9)])
    _record_format_file(
        sid, file_name="a.log", detected_format="combined", total_lines=1000, rejected_lines=1
    )
    body = client.get(f"/api/v1/sessions/{sid}/coverage").json()
    drift = body["format_drift"]
    assert drift is not None
    assert drift["multiple_formats"] is False
    assert drift["high_rejection_files"] == []


def test_format_drift_absent_without_ingest_files(client: TestClient) -> None:
    sid = _seed(client, [_hit(10, 9)])
    body = client.get(f"/api/v1/sessions/{sid}/coverage").json()
    assert body["format_drift"] is None


def test_arrival_lag_ignores_unfinished_files(client: TestClient) -> None:
    """Un fichier encore en traitement (sans window_end) est écarté."""
    sid = _seed(client, [_hit(10, 9)])
    with session_db_connection(sid) as conn:
        conn.execute(
            "INSERT INTO ingest_files (id, file_name, ingested_at, status) "
            "VALUES (?, ?, ?, 'processing')",
            (str(uuid.uuid4()), "in-flight.log", datetime(2026, 4, 10, 12, 0, 0)),
        )
    body = client.get(f"/api/v1/sessions/{sid}/coverage").json()
    assert body["arrival_lag"] is None


def test_coverage_detects_missing_and_partial_days(client: TestClient) -> None:
    # Fenêtre 10 → 14 avril. Le 12 est ABSENT ; le 13 n'a que 2 heures ;
    # 10 (premier) et 14 (dernier) sont partiels par construction (ignorés).
    hits = [
        _hit(10, 23),  # premier jour, 1 heure — bord, ignoré
        *[_hit(11, h) for h in range(24)],  # jour complet
        _hit(13, 9),
        _hit(13, 10),  # jour intermédiaire partiel
        _hit(14, 0),  # dernier jour — bord, ignoré
    ]
    sid = _seed(client, hits)

    res = client.get(f"/api/v1/sessions/{sid}/coverage")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["window_start"] == "2026-04-10"
    assert body["window_end"] == "2026-04-14"
    assert body["days_expected"] == 5
    assert body["days_present"] == 4
    assert body["missing_days"] == ["2026-04-12"]
    assert body["day_coverage_pct"] == 80.0

    assert len(body["partial_days"]) == 1
    partial = body["partial_days"][0]
    assert partial["date"] == "2026-04-13"
    assert partial["hours_present"] == 2
    assert 9 not in partial["missing_hours"]
    assert 10 not in partial["missing_hours"]
    assert len(partial["missing_hours"]) == 22


def test_coverage_full_session_has_no_gaps(client: TestClient) -> None:
    hits = [_hit(day, h) for day in (10, 11, 12) for h in range(24)]
    sid = _seed(client, hits)

    body = client.get(f"/api/v1/sessions/{sid}/coverage").json()
    assert body["day_coverage_pct"] == 100.0
    assert body["missing_days"] == []
    assert body["partial_days"] == []
    assert body["missing_days_truncated"] is False


def test_coverage_single_day_session(client: TestClient) -> None:
    """Un seul jour : pas de trous possibles, pas de faux positifs."""
    sid = _seed(client, [_hit(10, 9), _hit(10, 12)])
    body = client.get(f"/api/v1/sessions/{sid}/coverage").json()
    assert body["days_expected"] == 1
    assert body["missing_days"] == []
    assert body["partial_days"] == []  # unique jour = bord, ignoré


def test_coverage_detects_duplicate_hits(client: TestClient) -> None:
    """Phase 6.3 étape 3 — même ligne ingérée deux fois = duplication."""
    base = [_hit(10, 9), _hit(10, 10), _hit(11, 9), _hit(11, 10)]
    # Le fichier du 11 a été uploadé deux fois : ses 2 hits sont dupliqués.
    sid = _seed(client, [*base, _hit(11, 9), _hit(11, 10)])

    body = client.get(f"/api/v1/sessions/{sid}/coverage").json()
    assert body["duplicate_hits"] == 2
    assert body["duplicate_pct"] == round(100.0 * 2 / 6, 2)
    assert body["duplicate_days"] == [{"date": "2026-04-11", "duplicate_hits": 2}]


def test_coverage_no_duplicates_on_distinct_lines(client: TestClient) -> None:
    """Deux hits à la même seconde mais URL différente ≠ duplication."""
    sid = _seed(client, [_hit(10, 9, path="/a"), _hit(10, 9, path="/b")])
    body = client.get(f"/api/v1/sessions/{sid}/coverage").json()
    assert body["duplicate_hits"] == 0
    assert body["duplicate_days"] == []


def test_coverage_per_host(client: TestClient) -> None:
    """Phase 6.3 étape 3 — un host disparu en cours de fenêtre est visible."""
    hits = [
        # www : présent tous les jours 10 → 12.
        *[_hit(d, 9, path=f"/w{d}", host="www.example.com") for d in (10, 11, 12)],
        # shop : livré le 10 puis le 12 — trou le 11 sur SA fenêtre.
        _hit(10, 10, path="/s10", host="shop.example.com"),
        _hit(12, 10, path="/s12", host="shop.example.com"),
        # Sans vhost ('' en base) : exclu de la ventilation.
        _hit(11, 11, path="/nohost"),
    ]
    sid = _seed(client, hits)

    body = client.get(f"/api/v1/sessions/{sid}/coverage").json()
    hosts = {h["host"]: h for h in body["hosts"]}
    assert set(hosts) == {"www.example.com", "shop.example.com"}
    assert hosts["www.example.com"]["days_present"] == 3
    assert hosts["www.example.com"]["days_expected"] == 3
    assert hosts["shop.example.com"]["days_present"] == 2
    assert hosts["shop.example.com"]["days_expected"] == 3
    assert hosts["shop.example.com"]["first_day"] == "2026-04-10"
    assert hosts["shop.example.com"]["last_day"] == "2026-04-12"
    assert body["hosts_truncated"] is False


def test_coverage_hosts_empty_without_vhost(client: TestClient) -> None:
    """Format sans virtualhost : la ventilation par host n'a pas de sens."""
    sid = _seed(client, [_hit(10, 9), _hit(10, 10)])
    body = client.get(f"/api/v1/sessions/{sid}/coverage").json()
    assert body["hosts"] == []
    assert body["hosts_truncated"] is False
