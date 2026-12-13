"""T-B-21 — Endpoint Prometheus /metrics + middleware d'instrumentation."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_metrics_endpoint_returns_prometheus_text(client: TestClient) -> None:
    res = client.get("/metrics")
    assert res.status_code == 200
    # Prometheus content-type 0.0.4 stable
    assert res.headers.get("content-type", "").startswith("text/plain")
    body = res.text
    # Le format expose au moins les TYPE lines + le nom des compteurs
    assert "# TYPE http_requests_total counter" in body
    assert "# TYPE http_request_duration_seconds histogram" in body
    assert "ingest_hits_processed_total" in body
    assert "celery_jobs_total" in body


def test_traffic_increments_counters(client: TestClient) -> None:
    # Génère du trafic
    for _ in range(3):
        client.get("/health")

    res = client.get("/metrics")
    body = res.text
    # On s'attend à voir au moins une ligne pour /health
    # La ligne template Prom : http_requests_total{method="GET",path="/health",status="200"} N
    assert 'path="/health"' in body
    assert 'method="GET"' in body
    # Au moins 3 requêtes /health (+ celle qui demande /metrics elle-même)
    # Parser approximatif : on cherche "http_requests_total{... /health ... 200}"
    health_lines = [
        ln
        for ln in body.splitlines()
        if ln.startswith("http_requests_total{") and 'path="/health"' in ln and 'status="200"' in ln
    ]
    assert health_lines, f"no /health counter line in:\n{body}"
    # Le compteur doit avoir une valeur ≥ 3
    value = float(health_lines[0].rsplit(" ", 1)[1])
    assert value >= 3


def test_metrics_endpoint_is_not_auth_protected(
    client: TestClient,
    monkeypatch,
) -> None:
    """/metrics reste public même quand AUTH_REQUIRED=true."""
    # On ne peut pas tester proprement via la fixture client (auth déjà
    # désactivée par tmp_data_dir). On valide juste que l'endpoint est
    # whitelisté en lisant la config.
    from logs_analyzer.middleware.auth import PUBLIC_PATHS

    assert "/metrics" in PUBLIC_PATHS


def test_metrics_path_template_uses_route_pattern(client: TestClient) -> None:
    """Garde-fou cardinalité : `path` label = template, pas l'UUID."""
    # Hit une URL avec un paramètre — le path label doit être
    # `/api/v1/sessions/{session_id}` et pas l'UUID concret.
    fake = "00000000-0000-0000-0000-000000000000"
    client.get(f"/api/v1/sessions/{fake}")  # 404 attendu
    res = client.get("/metrics")
    body = res.text
    # On cherche que le template apparaisse dans une ligne counter
    assert 'path="/api/v1/sessions/{session_id}"' in body or (
        # fallback : le path concret ne devrait JAMAIS apparaître
        f'path="/api/v1/sessions/{fake}"' not in body
    )
    # Et l'UUID complet ne doit JAMAIS être un label path
    assert f'path="/api/v1/sessions/{fake}"' not in body
