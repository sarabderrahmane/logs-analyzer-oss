"""T-B-26 — Vérifie le polish OpenAPI."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_openapi_has_tags_metadata(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    tags = {t["name"] for t in spec.get("tags", [])}
    assert {"meta", "sessions", "jobs"} <= tags


def test_openapi_describes_apikey_security_scheme(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    schemes = spec.get("components", {}).get("securitySchemes", {})
    assert "APIKeyHeader" in schemes
    s = schemes["APIKeyHeader"]
    assert s["type"] == "apiKey"
    assert s["in"] == "header"
    assert s["name"] == "X-API-Key"


def test_openapi_endpoints_document_404_response(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    op = spec["paths"]["/api/v1/sessions/{session_id}"]["get"]
    responses = op.get("responses", {})
    assert "404" in responses
    # Le schema 404 référence ErrorResponse
    schema_ref = responses["404"]["content"]["application/json"]["schema"]
    assert schema_ref.get("$ref", "").endswith("/ErrorResponse")


def test_openapi_analytics_endpoint_documents_409(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    op = spec["paths"]["/api/v1/sessions/{session_id}/stats"]["get"]
    responses = op.get("responses", {})
    assert "409" in responses


def test_openapi_app_metadata(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    info = spec["info"]
    assert info["title"] == "Logs Analyzer"
    assert info.get("license", {}).get("name") == "AGPL-3.0"
    assert info.get("contact", {}).get("name") == "logs-analyzer"
