"""Phase 6.2 étape 1 — métriques externes par URL (/sessions/{id}/metrics)."""

from __future__ import annotations

import io

from fastapi.testclient import TestClient


def _create_session(client: TestClient) -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "metrics", "site_url": "https://example.com"},
    )
    return res.json()["id"]


def _import(client: TestClient, sid: str, csv_text: str, name: str = "metrics.csv"):
    return client.post(
        f"/api/v1/sessions/{sid}/metrics/import",
        files={"file": (name, io.BytesIO(csv_text.encode("utf-8")), "text/csv")},
    )


def test_import_types_and_catalog(client: TestClient) -> None:
    sid = _create_session(client)
    res = _import(
        client,
        sid,
        "url,marge,categorie\n"
        "/produit/a,12.5,peinture\n"
        "https://example.com/produit/b?couleur=rouge,8,outillage\n"
        ",99,ignore\n",  # URL vide → ligne sautée
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["rows_imported"] == 4  # 2 URLs × 2 métriques
    assert body["rows_skipped"] == 1
    by_name = {m["metric"]: m for m in body["metrics"]}
    assert by_name["marge"]["kind"] == "number"
    assert by_name["marge"]["min_value"] == 8.0
    assert by_name["marge"]["max_value"] == 12.5
    assert by_name["categorie"]["kind"] == "text"

    catalog = client.get(f"/api/v1/sessions/{sid}/metrics").json()
    assert {m["metric"] for m in catalog} == {"marge", "categorie"}
    assert catalog[0]["source_file"] == "metrics.csv"


def test_reimport_replaces_metric(client: TestClient) -> None:
    sid = _create_session(client)
    _import(client, sid, "url,marge\n/a,10\n/b,20\n")
    res = _import(client, sid, "url,marge\n/a,99\n")
    assert res.status_code == 201
    catalog = client.get(f"/api/v1/sessions/{sid}/metrics").json()
    assert len(catalog) == 1
    assert catalog[0]["urls"] == 1
    assert catalog[0]["min_value"] == 99.0


def test_queryable_in_sql_explorer(client: TestClient, monkeypatch) -> None:
    """La table url_metrics est immédiatement requêtable dans la console SQL."""
    from logs_analyzer.config import get_settings

    monkeypatch.setattr(get_settings(), "sql_console_enabled", True)
    sid = _create_session(client)
    _import(client, sid, "url,marge\n/produit/a,12.5\n")

    res = client.post(
        f"/api/v1/sessions/{sid}/sql",
        json={"query": "SELECT metric, value_num FROM url_metrics ORDER BY metric"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["rows"] == [["marge", 12.5]]


def test_delete_metric(client: TestClient) -> None:
    sid = _create_session(client)
    _import(client, sid, "url,marge\n/a,10\n")
    assert client.delete(f"/api/v1/sessions/{sid}/metrics/marge").status_code == 204
    assert client.get(f"/api/v1/sessions/{sid}/metrics").json() == []
    assert client.delete(f"/api/v1/sessions/{sid}/metrics/marge").status_code == 404


def test_missing_url_column_is_422(client: TestClient) -> None:
    sid = _create_session(client)
    res = _import(client, sid, "page_name,marge\n/a,10\n")
    assert res.status_code == 422
    assert "url" in res.text


def test_no_metric_column_is_422(client: TestClient) -> None:
    sid = _create_session(client)
    res = _import(client, sid, "url\n/a\n")
    assert res.status_code == 422


def test_url_hash_matches_log_hits(client: TestClient) -> None:
    """La jointure sur url_full_hash matche les hits ingérés."""
    from logs_analyzer.storage import url_full_hash

    sid = _create_session(client)
    _import(client, sid, "url,marge\nhttps://example.com/produit/a,5\n")
    from logs_analyzer.storage import session_db_connection

    with session_db_connection(sid, read_only=True) as conn:
        row = conn.execute("SELECT url_full_hash FROM url_metrics").fetchone()
    assert str(row[0]) == str(url_full_hash("/produit/a", ""))


# ---------------------------------------------------------------------------
# Étape 2 — metric_filter dans les segments (endpoints analytics)
# ---------------------------------------------------------------------------

_GOOGLEBOT_UA = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"


def _seed_hits_and_metrics(client: TestClient) -> str:
    """2 hits googlebot (/riche, /pauvre) + métriques marge et categorie."""
    sid = _create_session(client)
    log = (
        f'66.249.66.1 - - [10/Apr/2026:09:00:00 +0000] "GET /riche HTTP/1.1" 200 10 "-" "{_GOOGLEBOT_UA}"\n'
        f'66.249.66.1 - - [10/Apr/2026:09:30:00 +0000] "GET /pauvre HTTP/1.1" 200 10 "-" "{_GOOGLEBOT_UA}"\n'
    )
    res = client.post(
        f"/api/v1/sessions/{sid}/upload?mode=replace",
        files={"file": ("x.log", io.BytesIO(log.encode()), "text/plain")},
    )
    assert res.status_code == 202, res.text
    _import(
        client,
        sid,
        "url,marge,categorie\n/riche,80,premium\n/pauvre,3,entree-de-gamme\n",
    )
    return sid


def _top_paths(client: TestClient, sid: str, qs: str) -> list[str]:
    res = client.get(f"/api/v1/sessions/{sid}/top-urls?{qs}")
    assert res.status_code == 200, res.text
    return [row["url_path"] for row in res.json()["items"]]


def test_metric_filter_numeric(client: TestClient) -> None:
    sid = _seed_hits_and_metrics(client)
    assert _top_paths(client, sid, "metric_filter=marge>=50") == ["/riche"]
    assert _top_paths(client, sid, "metric_filter=marge<10") == ["/pauvre"]
    assert len(_top_paths(client, sid, "")) == 2


def test_metric_filter_text_and_contains(client: TestClient) -> None:
    sid = _seed_hits_and_metrics(client)
    assert _top_paths(client, sid, "metric_filter=categorie=premium") == ["/riche"]
    assert _top_paths(client, sid, "metric_filter=categorie~gamme") == ["/pauvre"]


def test_metric_filter_in_named_segment(client: TestClient) -> None:
    """« Pages à forte marge » sauvegardé puis appliqué par segment_id."""
    sid = _seed_hits_and_metrics(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/segments",
        json={
            "name": "Forte marge",
            "scope": "session",
            "params": {"metric_filter": "marge>=50"},
        },
    )
    assert res.status_code == 201, res.text
    seg_id = res.json()["id"]
    assert _top_paths(client, sid, f"segment_id={seg_id}") == ["/riche"]
    # Le param explicite garde la priorité sur celui du segment.
    assert _top_paths(client, sid, f"segment_id={seg_id}&metric_filter=marge<10") == ["/pauvre"]


def test_metric_filter_invalid_syntax_is_422(client: TestClient) -> None:
    sid = _seed_hits_and_metrics(client)
    assert client.get(f"/api/v1/sessions/{sid}/top-urls?metric_filter=marge").status_code == 422
    assert client.get(f"/api/v1/sessions/{sid}/top-urls?metric_filter=marge>abc").status_code == 422
    # Un segment nommé avec une expression invalide est refusé à la création.
    res = client.post(
        f"/api/v1/sessions/{sid}/segments",
        json={"name": "X", "params": {"metric_filter": "pas-d-operateur"}},
    )
    assert res.status_code == 422


# ---------------------------------------------------------------------------
# Phase 6.5 — import programmatique + connecteur GA4
# ---------------------------------------------------------------------------


def test_import_metric_values_programmatic(client: TestClient) -> None:
    from logs_analyzer.services.url_metrics import import_metric_values, list_metrics

    sid = _create_session(client)
    res = import_metric_values(
        sid,
        "ga4_sessions",
        {"/a": 120, "https://example.com/b?x=1": 30, "": 99},  # URL vide ignorée
        source_file="ga4:properties/1",
    )
    assert res.rows_imported == 2
    assert res.rows_skipped == 1
    cat = {m["metric"]: m for m in list_metrics(sid)}
    assert cat["ga4_sessions"]["kind"] == "number"
    assert cat["ga4_sessions"]["min_value"] == 30.0
    assert cat["ga4_sessions"]["max_value"] == 120.0
    assert cat["ga4_sessions"]["source_file"] == "ga4:properties/1"


def test_ga4_sync_endpoint(client: TestClient, monkeypatch) -> None:
    """POST ga4-sync : la couche réseau est mockée, le reste réel."""
    import logs_analyzer.services.ga4_sync as ga4

    monkeypatch.setattr(
        ga4, "_run_report", lambda prop, metric, days: {"/produit/a": 200, "/produit/b": 50}
    )
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/metrics/ga4-sync",
        json={"property_id": "123456", "metric": "sessions", "days": 28},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["rows_imported"] == 2
    assert body["metrics"][0]["metric"] == "ga4_sessions"

    # Immédiatement dans le catalogue.
    cat = client.get(f"/api/v1/sessions/{sid}/metrics").json()
    assert any(m["metric"] == "ga4_sessions" for m in cat)


def test_ga4_sync_unknown_metric_is_422(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/metrics/ga4-sync",
        json={"property_id": "123456", "metric": "bogus_metric"},
    )
    assert res.status_code == 422


def test_ga4_sync_invalid_property_is_422(client: TestClient, monkeypatch) -> None:
    import logs_analyzer.services.ga4_sync as ga4

    monkeypatch.setattr(ga4, "_run_report", lambda *a, **k: {"/a": 1})
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/metrics/ga4-sync",
        json={"property_id": "not-a-property", "metric": "sessions"},
    )
    assert res.status_code == 422


def test_ga4_metrics_catalog_endpoint(client: TestClient) -> None:
    res = client.get("/api/v1/sessions/metrics/ga4/metrics")
    assert res.status_code == 200
    assert res.json()["sessions"] == "ga4_sessions"


# ---------------------------------------------------------------------------
# Phase 6.5 étape 2 — connecteur Matomo
# ---------------------------------------------------------------------------


def test_matomo_sync_endpoint(client: TestClient, monkeypatch) -> None:
    import logs_analyzer.services.matomo_sync as matomo

    monkeypatch.setattr(matomo, "is_url_blocked", lambda *a, **k: False)
    monkeypatch.setattr(
        matomo,
        "_fetch_page_metrics",
        lambda base, token, site, metric, days: {"/produit/a": 300, "/blog/b": 90},
    )
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/metrics/matomo-sync",
        json={
            "base_url": "https://matomo.example.com",
            "token_auth": "secret-token",
            "site_id": "3",
            "metric": "nb_visits",
            "days": 28,
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["rows_imported"] == 2
    assert body["metrics"][0]["metric"] == "matomo_visits"
    cat = client.get(f"/api/v1/sessions/{sid}/metrics").json()
    src = next(m for m in cat if m["metric"] == "matomo_visits")["source_file"]
    # Le token n'apparaît jamais dans la source tracée.
    assert "secret-token" not in src
    assert src.startswith("matomo:matomo.example.com:site3")


def test_matomo_sync_ssrf_blocked_is_422(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/metrics/matomo-sync",
        json={
            "base_url": "http://127.0.0.1:8080",
            "token_auth": "t",
            "site_id": "1",
            "metric": "nb_visits",
        },
    )
    assert res.status_code == 422
    assert "SSRF" in res.text or "refused" in res.text


def test_matomo_sync_unknown_metric_is_422(client: TestClient, monkeypatch) -> None:
    import logs_analyzer.services.matomo_sync as matomo

    monkeypatch.setattr(matomo, "is_url_blocked", lambda *a, **k: False)
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/metrics/matomo-sync",
        json={
            "base_url": "https://matomo.example.com",
            "token_auth": "t",
            "site_id": "1",
            "metric": "bogus",
        },
    )
    assert res.status_code == 422


def test_matomo_sync_invalid_site_is_422(client: TestClient, monkeypatch) -> None:
    import logs_analyzer.services.matomo_sync as matomo

    monkeypatch.setattr(matomo, "is_url_blocked", lambda *a, **k: False)
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/metrics/matomo-sync",
        json={
            "base_url": "https://matomo.example.com",
            "token_auth": "t",
            "site_id": "abc",
            "metric": "nb_visits",
        },
    )
    assert res.status_code == 422


def test_matomo_metrics_catalog_endpoint(client: TestClient) -> None:
    res = client.get("/api/v1/sessions/metrics/matomo/metrics")
    assert res.status_code == 200
    assert res.json()["nb_visits"] == "matomo_visits"


# ---------------------------------------------------------------------------
# Phase 6.5 étape 3 — connecteur Splunk
# ---------------------------------------------------------------------------


def test_splunk_sync_endpoint(client: TestClient, monkeypatch) -> None:
    import logs_analyzer.services.splunk_sync as splunk

    monkeypatch.setattr(splunk, "is_url_blocked", lambda *a, **k: False)
    monkeypatch.setattr(
        splunk,
        "_run_search",
        lambda base, token, search, url_field, value_field, days: {
            "/produit/a": 42,
            "/blog/b": 7,
        },
    )
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/metrics/splunk-sync",
        json={
            "base_url": "https://splunk.example.com:8089",
            "token": "secret-splunk-token",
            "search": "search index=web | stats count by url",
            "url_field": "url",
            "value_field": "count",
            "metric_name": "splunk_hits",
            "days": 28,
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["rows_imported"] == 2
    assert body["metrics"][0]["metric"] == "splunk_hits"
    cat = client.get(f"/api/v1/sessions/{sid}/metrics").json()
    src = next(m for m in cat if m["metric"] == "splunk_hits")["source_file"]
    # Ni le token ni la recherche n'apparaissent dans la source tracée.
    assert "secret-splunk-token" not in src
    assert "index=web" not in src
    assert src.startswith("splunk:splunk.example.com:8089:splunk_hits")


def test_splunk_sync_ssrf_blocked_is_422(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/metrics/splunk-sync",
        json={
            "base_url": "http://127.0.0.1:8089",
            "token": "t",
            "search": "search index=web | stats count by url",
            "value_field": "count",
            "metric_name": "splunk_hits",
        },
    )
    assert res.status_code == 422
    assert "SSRF" in res.text or "refused" in res.text


def test_splunk_sync_invalid_metric_name_is_422(client: TestClient, monkeypatch) -> None:
    import logs_analyzer.services.splunk_sync as splunk

    monkeypatch.setattr(splunk, "is_url_blocked", lambda *a, **k: False)
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/metrics/splunk-sync",
        json={
            "base_url": "https://splunk.example.com:8089",
            "token": "t",
            "search": "search index=web | stats count by url",
            "value_field": "count",
            "metric_name": "1-bad name",
        },
    )
    assert res.status_code == 422


def test_splunk_run_search_parses_json_lines() -> None:
    """La couche réseau extrait (url, valeur) du JSON ligne-par-ligne."""
    import httpx

    import logs_analyzer.services.splunk_sync as splunk

    lines = "\n".join(
        [
            '{"preview":false,"result":{"url":"/a","count":"42"}}',
            '{"preview":false,"result":{"url":"/b","count":"7"}}',
            '{"preview":false,"result":{"url":"/c","count":"not-a-number"}}',
            "",
            '{"messages":[{"type":"INFO"}]}',
        ]
    )

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer tok"
        return httpx.Response(200, text=lines)

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client

    def fake_client(*a, **k):
        k["transport"] = transport
        return real_client(*a, **k)

    import unittest.mock as m

    with m.patch.object(httpx, "Client", fake_client):
        out = splunk._run_search(
            "https://splunk.example.com:8089", "tok", "search x", "url", "count", 7
        )
    assert out == {"/a": 42.0, "/b": 7.0}


# ---------------------------------------------------------------------------
# Phase 6.5 étape 3 — connecteur BigQuery
# ---------------------------------------------------------------------------


def test_bigquery_sync_endpoint(client: TestClient, monkeypatch) -> None:
    import logs_analyzer.services.bigquery_sync as bq

    monkeypatch.setattr(
        bq,
        "_run_query",
        lambda project, query, url_col, val_col: {"/produit/a": 120, "/b": 5},
    )
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/metrics/bigquery-sync",
        json={
            "project_id": "my-proj-123",
            "query": "SELECT url, clicks FROM `d.t`",
            "url_column": "url",
            "value_column": "clicks",
            "metric_name": "bq_clicks",
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["rows_imported"] == 2
    assert body["metrics"][0]["metric"] == "bq_clicks"
    cat = client.get(f"/api/v1/sessions/{sid}/metrics").json()
    src = next(m for m in cat if m["metric"] == "bq_clicks")["source_file"]
    # La requête SQL n'apparaît pas dans la source tracée.
    assert "SELECT" not in src
    assert src == "bigquery:my-proj-123:bq_clicks"


def test_bigquery_sync_invalid_metric_name_is_422(client: TestClient, monkeypatch) -> None:
    import logs_analyzer.services.bigquery_sync as bq

    monkeypatch.setattr(bq, "_run_query", lambda *a, **k: {"/a": 1})
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/metrics/bigquery-sync",
        json={
            "project_id": "p",
            "query": "SELECT 1",
            "value_column": "v",
            "metric_name": "bad name!",
        },
    )
    assert res.status_code == 422


def test_bigquery_run_query_projects_columns() -> None:
    """La couche réseau projette les colonnes url/valeur d'un résultat."""
    import logs_analyzer.services.bigquery_sync as bq

    fake_resp = {
        "jobComplete": True,
        "schema": {"fields": [{"name": "url"}, {"name": "n"}, {"name": "clicks"}]},
        "rows": [
            {"f": [{"v": "/a"}, {"v": "x"}, {"v": "42"}]},
            {"f": [{"v": "/b"}, {"v": "y"}, {"v": "7"}]},
            {"f": [{"v": ""}, {"v": "z"}, {"v": "9"}]},
        ],
    }

    class _Jobs:
        def query(self, **kwargs):
            class _Exec:
                def execute(self_inner):
                    return fake_resp

            return _Exec()

    class _Svc:
        def jobs(self):
            return _Jobs()

    bq._build_service = lambda: _Svc()  # type: ignore[assignment]
    out = bq._run_query("p", "SELECT url, n, clicks FROM t", "url", "clicks")
    assert out == {"/a": 42.0, "/b": 7.0}
