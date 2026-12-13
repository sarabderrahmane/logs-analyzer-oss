"""T-B-10 — Test E2E upload async (Celery eager) + polling /api/jobs/{id}.

CELERY_TASK_ALWAYS_EAGER=true (cf. conftest) → la task `ingest_task` est
exécutée *synchrone* dans le handler HTTP. Donc dès que l'upload retourne,
le job est en state=done. Le test vérifie :
1. POST /upload retourne 202 + job_id valide.
2. GET /api/jobs/{id} retourne state=done + total_hits>0.
3. Les analytics sont bien remplies (la session est processed).
"""

from __future__ import annotations

import io
import uuid
from pathlib import Path


def _quota_client(monkeypatch, tmp_data_dir, **env: str):  # type: ignore[no-untyped-def]
    from fastapi.testclient import TestClient

    from logs_analyzer import config as config_mod
    from logs_analyzer.main import create_app

    for key, value in env.items():
        monkeypatch.setenv(key, value)
    config_mod.get_settings.cache_clear()
    return TestClient(create_app())


def test_upload_returns_202_and_job_id(client, logs_fixtures_dir: Path) -> None:  # type: ignore[no-untyped-def]
    # 1. Créer une session
    resp = client.post(
        "/api/sessions",
        json={"label": "upload-test", "site_url": "https://example.com"},
    )
    assert resp.status_code == 201
    sid = resp.json()["id"]

    # 2. Upload un fichier de logs (Apache combined sample)
    log_content = (logs_fixtures_dir / "apache_combined_sample.log").read_bytes()
    resp = client.post(
        f"/api/sessions/{sid}/upload",
        files={"file": ("apache.log", io.BytesIO(log_content), "text/plain")},
    )
    assert resp.status_code == 202
    body = resp.json()
    assert "job_id" in body
    # Validate UUID format
    uuid.UUID(body["job_id"])
    assert body["state"] == "queued"
    assert body["session_id"] == sid
    assert body["poll_url"] == f"/api/jobs/{body['job_id']}"
    assert body["stream_url"] == f"/api/jobs/{body['job_id']}/stream"
    sess = client.get(f"/api/sessions/{sid}").json()
    assert sess["uploaded_bytes"] == len(log_content)


def test_upload_eager_completes_synchronously(client, logs_fixtures_dir: Path) -> None:  # type: ignore[no-untyped-def]
    """En mode CELERY_TASK_ALWAYS_EAGER, le job est done dès que /upload
    retourne (la task tourne dans le handler)."""
    resp = client.post(
        "/api/sessions",
        json={"label": "eager-test", "site_url": "https://example.com"},
    )
    sid = resp.json()["id"]

    log_content = (logs_fixtures_dir / "apache_combined_sample.log").read_bytes()
    resp = client.post(
        f"/api/sessions/{sid}/upload",
        files={"file": ("apache.log", io.BytesIO(log_content), "text/plain")},
    )
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]

    # 3. Polling — le job doit être done
    job_resp = client.get(f"/api/jobs/{job_id}")
    assert job_resp.status_code == 200
    job = job_resp.json()
    assert job["state"] == "done", f"Got state={job['state']}, error={job.get('error')}"
    assert job["progress_pct"] == 100.0
    assert job["hits_processed"] == 10  # apache_combined_sample.log a 10 lignes

    # 4. Session doit avoir status=processed
    sess = client.get(f"/api/sessions/{sid}").json()
    assert sess["status"] == "processed"
    assert sess["total_hits"] == 10

    from logs_analyzer.services.analytics_cache import get_dashboard_summary

    cached = get_dashboard_summary(sid)
    assert cached is not None
    assert cached["waste"]["total"] >= 1


def test_upload_invalid_session_id(client) -> None:  # type: ignore[no-untyped-def]
    resp = client.post(
        "/api/sessions/not-a-uuid/upload",
        files={"file": ("x.log", io.BytesIO(b"abc"), "text/plain")},
    )
    assert resp.status_code in (404, 422)


def test_upload_corrupted_rar_returns_202_and_failed_job(client) -> None:  # type: ignore[no-untyped-def]
    """Un .rar corrompu est accepte (202), mais le job finit en failed."""
    sess = client.post(
        "/api/sessions",
        json={"label": "rar", "site_url": "https://example.com"},
    ).json()
    resp = client.post(
        f"/api/sessions/{sess['id']}/upload",
        files={"file": ("logs.rar", io.BytesIO(b"Rar!\x1a\x07\x00fakebody"), "application/x-rar")},
    )
    assert resp.status_code == 202, resp.text
    job_id = resp.json()["job_id"]
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["state"] == "failed"
    assert job["error"]


def test_upload_rejects_binary_image(client) -> None:  # type: ignore[no-untyped-def]
    """Les images / executables restent bloques en 415."""
    sess = client.post(
        "/api/sessions",
        json={"label": "img", "site_url": "https://example.com"},
    ).json()
    resp = client.post(
        f"/api/sessions/{sess['id']}/upload",
        files={"file": ("photo.png", io.BytesIO(b"\x89PNG\r\n\x1a\n"), "image/png")},
    )
    assert resp.status_code == 415


def test_upload_rejects_session_quota(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    with _quota_client(monkeypatch, tmp_data_dir, MAX_SESSION_UPLOAD_BYTES="5") as client:
        sess = client.post(
            "/api/sessions",
            json={"label": "quota", "site_url": "https://example.com"},
        ).json()
        resp = client.post(
            f"/api/sessions/{sess['id']}/upload",
            files={"file": ("x.log", io.BytesIO(b"123456"), "text/plain")},
        )
        assert resp.status_code == 413
        assert "session upload quota exceeded" in resp.text
        refreshed = client.get(f"/api/sessions/{sess['id']}").json()
        assert refreshed["uploaded_bytes"] == 0


def test_upload_rejects_project_quota(monkeypatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    with _quota_client(monkeypatch, tmp_data_dir, MAX_PROJECT_UPLOAD_BYTES="10") as client:
        first = client.post(
            "/api/sessions",
            json={"label": "q1", "site_url": "https://example.com"},
        ).json()
        second = client.post(
            "/api/sessions",
            json={"label": "q2", "site_url": "https://example.com"},
        ).json()
        first_upload = client.post(
            f"/api/sessions/{first['id']}/upload",
            files={"file": ("a.log", io.BytesIO(b"123456"), "text/plain")},
        )
        assert first_upload.status_code == 202, first_upload.text

        second_upload = client.post(
            f"/api/sessions/{second['id']}/upload",
            files={"file": ("b.log", io.BytesIO(b"12345"), "text/plain")},
        )
        assert second_upload.status_code == 413
        assert "project upload quota exceeded" in second_upload.text


def test_upload_zip_with_logs(client, logs_fixtures_dir: Path) -> None:  # type: ignore[no-untyped-def]
    """Un .zip contenant des logs valides doit etre extrait + ingere."""
    import zipfile as _zip

    log_content = (logs_fixtures_dir / "apache_combined_sample.log").read_bytes()
    buf = io.BytesIO()
    with _zip.ZipFile(buf, "w", compression=_zip.ZIP_DEFLATED) as zf:
        zf.writestr("logs/day1.log", log_content)
        zf.writestr("logs/day2.log", log_content)
    buf.seek(0)

    sess = client.post(
        "/api/sessions",
        json={"label": "zip", "site_url": "https://example.com"},
    ).json()
    resp = client.post(
        f"/api/sessions/{sess['id']}/upload",
        files={"file": ("logs.zip", buf, "application/zip")},
    )
    assert resp.status_code == 202, resp.text
    job_id = resp.json()["job_id"]
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["state"] == "done", f"Got state={job['state']}, error={job.get('error')}"
    # Deux fois le contenu (10 hits chacun).
    assert job["hits_processed"] == 20


def test_upload_unparseable_text_returns_202_and_failed_job(
    client, logs_fixtures_dir: Path
) -> None:  # type: ignore[no-untyped-def]
    """Texte non reconnu → 202 + job en state=failed (en eager mode aussi)."""
    sess = client.post(
        "/api/sessions",
        json={"label": "garbage", "site_url": "https://example.com"},
    ).json()
    resp = client.post(
        f"/api/sessions/{sess['id']}/upload",
        files={"file": ("x.log", io.BytesIO(b"not a log file at all\nrandom\n"), "text/plain")},
    )
    # En eager mode, l'erreur d'ingest est captee dans jobs, pas propagee.
    assert resp.status_code == 202, resp.text
    job_id = resp.json()["job_id"]
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["state"] == "failed"
    assert job["error"]


def test_get_job_invalid_uuid(client) -> None:  # type: ignore[no-untyped-def]
    resp = client.get("/api/jobs/not-a-uuid")
    assert resp.status_code in (404, 422)


def test_get_job_not_found(client) -> None:  # type: ignore[no-untyped-def]
    valid = "00000000-0000-4000-8000-000000000000"
    resp = client.get(f"/api/jobs/{valid}")
    assert resp.status_code == 404


def test_list_jobs_returns_recent_first(client, logs_fixtures_dir: Path) -> None:  # type: ignore[no-untyped-def]
    """Après quelques uploads, /api/jobs liste les jobs ordre desc."""
    for i in range(3):
        sess = client.post(
            "/api/sessions",
            json={"label": f"s{i}", "site_url": "https://example.com"},
        ).json()
        log_content = (logs_fixtures_dir / "apache_combined_sample.log").read_bytes()
        client.post(
            f"/api/sessions/{sess['id']}/upload",
            files={"file": ("x.log", io.BytesIO(log_content), "text/plain")},
        )
    # T-B-18 — /api/jobs renvoie désormais Page[IngestJobRead]
    resp = client.get("/api/jobs?per_page=10")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] >= 3
    # State des 3 derniers : done (eager mode)
    assert all(j["state"] == "done" for j in body["items"][:3])
