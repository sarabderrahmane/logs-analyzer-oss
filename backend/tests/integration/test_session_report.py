"""Integration test for GET /api/v1/sessions/{id}/report (Phase G)."""

from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient


def _create_processed_session(client: TestClient, logs_dir: Path) -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "Test SEO", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    log_content = (logs_dir / "apache_combined_sample.log").read_bytes()
    upload = client.post(
        f"/api/v1/sessions/{sid}/upload",
        files={"file": ("x.log", io.BytesIO(log_content), "text/plain")},
    )
    assert upload.status_code == 202
    return sid


def test_report_returns_markdown(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/report")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/markdown")
    body = res.text
    # Sections principales présentes
    assert "# Audit logs SEO" in body
    assert "## Vue d'ensemble" in body
    assert "## Bots" in body
    assert "## Status codes Googlebot" in body
    assert "## Top URLs Googlebot" in body
    # KPIs Googlebot remontent (sample log a des hits Googlebot)
    assert "googlebot" in body.lower()


def test_report_download_sets_attachment_header(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/report?download=1")
    assert res.status_code == 200
    cd = res.headers.get("content-disposition", "")
    assert "attachment" in cd
    assert ".md" in cd


def test_report_respects_segment_filters(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(
        f"/api/v1/sessions/{sid}/report?section=produits&status_min=300",
    )
    assert res.status_code == 200, res.text
    body = res.text
    assert "**Segment**" in body
    assert "| Total hits Googlebot | 1 |" in body
    assert "| /produits/chaussures-running | 1 |" in body
    assert "| /produits/chaussures-trail |" not in body


def test_report_unknown_session_returns_404(client: TestClient) -> None:
    res = client.get("/api/v1/sessions/00000000-0000-0000-0000-000000000000/report")
    assert res.status_code == 404


def test_report_html_is_printable_document(client: TestClient, logs_fixtures_dir: Path) -> None:
    """Phase 6.6 — rapport HTML autonome et imprimable."""
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/report.html")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/html")
    body = res.text
    assert body.startswith("<!doctype html>")
    # CSS d'impression inline (autonome, pas de dépendance externe).
    assert "@media print" in body
    assert "<style>" in body
    # Sections exécutives présentes.
    assert "Rapport de session" in body
    assert "Activité des bots" in body
    assert "Gaspillage du crawl" in body
    assert "Top URLs Googlebot" in body
    # KPI Googlebot remonte (le sample a des hits Googlebot).
    assert "googlebot" in body.lower()


def test_report_html_download_sets_attachment(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/report.html?download=1")
    assert res.status_code == 200
    cd = res.headers.get("content-disposition", "")
    assert "attachment" in cd
    assert ".html" in cd


def test_report_html_escapes_session_label(client: TestClient, logs_fixtures_dir: Path) -> None:
    """Un label piégé ne casse pas le HTML (échappement)."""
    res = client.post(
        "/api/v1/sessions",
        json={"label": "<script>x</script>", "site_url": "https://example.com"},
    )
    sid = res.json()["id"]
    import io

    log_content = (logs_fixtures_dir / "apache_combined_sample.log").read_bytes()
    client.post(
        f"/api/v1/sessions/{sid}/upload",
        files={"file": ("x.log", io.BytesIO(log_content), "text/plain")},
    )
    body = client.get(f"/api/v1/sessions/{sid}/report.html").text
    assert "<script>x</script>" not in body
    assert "&lt;script&gt;" in body


def test_report_email_not_configured_is_503(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.post(
        f"/api/v1/sessions/{sid}/report/email",
        json={"to": "seo@example.com"},
    )
    assert res.status_code == 503
    assert "SMTP" in res.text


def test_report_email_sends_when_configured(
    client: TestClient, logs_fixtures_dir: Path, monkeypatch
) -> None:
    from logs_analyzer.config import get_settings
    from logs_analyzer.services import email_report

    monkeypatch.setattr(get_settings(), "smtp_host", "smtp.example.com")
    monkeypatch.setattr(get_settings(), "smtp_from", "reports@example.com")
    captured: list = []
    monkeypatch.setattr(email_report, "_send_message", lambda msg, **k: captured.append(msg))

    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.post(
        f"/api/v1/sessions/{sid}/report/email",
        json={"to": "seo@example.com", "subject": "Audit hebdo"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["sent"] is True
    assert body["to"] == "seo@example.com"
    assert body["from"] == "reports@example.com"
    # Le message a bien été remis au transport, avec le HTML du rapport.
    assert len(captured) == 1
    msg = captured[0]
    assert msg["Subject"] == "Audit hebdo"
    assert msg["To"] == "seo@example.com"
    html_part = msg.get_payload()[-1].get_payload(decode=True).decode()
    assert "Rapport de session" in html_part


def test_report_email_invalid_recipient_is_422(
    client: TestClient, logs_fixtures_dir: Path, monkeypatch
) -> None:
    from logs_analyzer.config import get_settings

    monkeypatch.setattr(get_settings(), "smtp_host", "smtp.example.com")
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.post(
        f"/api/v1/sessions/{sid}/report/email",
        json={"to": "not-an-email"},
    )
    assert res.status_code == 422


def test_report_share_snapshot_and_resolve(client: TestClient, logs_fixtures_dir: Path) -> None:
    """Phase 6.6 — lien court : snapshot figé, résolu en HTML."""
    sid = _create_processed_session(client, logs_fixtures_dir)
    created = client.post(
        f"/api/v1/sessions/{sid}/report/share",
        json={"ttl_days": 30},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    token = body["id"]
    assert body["url"].endswith(f"/report/shared/{token}")
    assert body["expires_at"]

    resolved = client.get(f"/api/v1/sessions/{sid}/report/shared/{token}")
    assert resolved.status_code == 200
    assert resolved.headers["content-type"].startswith("text/html")
    assert "Rapport de session" in resolved.text


def test_report_share_is_frozen_snapshot(client: TestClient, logs_fixtures_dir: Path) -> None:
    """Le partage fige le rapport : le HTML est stocké tel quel."""
    import io

    from logs_analyzer.services.shared_report import resolve_share

    sid = _create_processed_session(client, logs_fixtures_dir)
    token = client.post(f"/api/v1/sessions/{sid}/report/share", json={"ttl_days": None}).json()[
        "id"
    ]
    frozen = resolve_share(sid, token)

    log_content = (logs_fixtures_dir / "apache_combined_sample.log").read_bytes()
    client.post(
        f"/api/v1/sessions/{sid}/upload?mode=append",
        files={"file": ("x.log", io.BytesIO(log_content), "text/plain")},
    )
    assert resolve_share(sid, token) == frozen


def test_report_share_unknown_token_404(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    res = client.get(f"/api/v1/sessions/{sid}/report/shared/nope")
    assert res.status_code == 404


def test_report_share_expired_410(client: TestClient, logs_fixtures_dir: Path) -> None:
    """Un lien expiré renvoie 410 (on force expires_at dans le passé)."""
    from logs_analyzer.services.shared_report import _conn

    sid = _create_processed_session(client, logs_fixtures_dir)
    token = client.post(f"/api/v1/sessions/{sid}/report/share", json={"ttl_days": 1}).json()["id"]
    with _conn() as c:
        c.execute(
            "UPDATE shared_reports SET expires_at = ? WHERE id = ?",
            ("2000-01-01T00:00:00Z", token),
        )
    res = client.get(f"/api/v1/sessions/{sid}/report/shared/{token}")
    assert res.status_code == 410


def test_report_share_revoke(client: TestClient, logs_fixtures_dir: Path) -> None:
    sid = _create_processed_session(client, logs_fixtures_dir)
    token = client.post(f"/api/v1/sessions/{sid}/report/share", json={"ttl_days": 30}).json()["id"]
    assert client.delete(f"/api/v1/sessions/{sid}/report/shared/{token}").status_code == 204
    assert client.get(f"/api/v1/sessions/{sid}/report/shared/{token}").status_code == 404
    assert client.delete(f"/api/v1/sessions/{sid}/report/shared/{token}").status_code == 404
