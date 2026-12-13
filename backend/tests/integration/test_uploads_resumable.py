"""Phase 5.3 — upload résumable par chunks (/sessions/{id}/uploads)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from logs_analyzer.config import upload_staging_dir


def _create_session(client: TestClient) -> str:
    res = client.post(
        "/api/v1/sessions",
        json={"label": "resumable", "site_url": "https://example.com"},
    )
    return res.json()["id"]


def _create_upload(
    client: TestClient,
    sid: str,
    content: bytes,
    *,
    file_name: str = "access.log",
    mode: str = "append",
) -> str:
    res = client.post(
        f"/api/v1/sessions/{sid}/uploads",
        json={
            "file_name": file_name,
            "size_bytes": len(content),
            "mode": mode,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["upload_id"]


def _put_chunk(client: TestClient, sid: str, uid: str, chunk: bytes, offset: int):
    return client.put(
        f"/api/v1/sessions/{sid}/uploads/{uid}?offset={offset}",
        content=chunk,
        headers={"Content-Type": "application/octet-stream"},
    )


def test_full_resumable_flow(client: TestClient, logs_fixtures_dir: Path) -> None:
    """create → 2 chunks → sonde → complete → hits ingérés."""
    content = (logs_fixtures_dir / "apache_combined_sample.log").read_bytes()
    sid = _create_session(client)
    uid = _create_upload(client, sid, content)

    half = len(content) // 2
    res = _put_chunk(client, sid, uid, content[:half], 0)
    assert res.status_code == 200, res.text
    assert res.json()["received_bytes"] == half

    # Sonde de reprise : l'offset serveur fait foi.
    probe = client.get(f"/api/v1/sessions/{sid}/uploads/{uid}").json()
    assert probe["received_bytes"] == half
    assert probe["status"] == "pending"

    res = _put_chunk(client, sid, uid, content[half:], half)
    assert res.status_code == 200, res.text
    assert res.json()["received_bytes"] == len(content)

    done = client.post(f"/api/v1/sessions/{sid}/uploads/{uid}/complete")
    assert done.status_code == 202, done.text
    body = done.json()
    assert body["file_name"] == "access.log"
    assert body["size_bytes"] == len(content)
    assert body["job_id"]

    # Celery eager : l'ingestion est déjà passée.
    stats = client.get(f"/api/v1/sessions/{sid}/stats").json()
    assert int(stats.get("total_hits", 0)) > 0
    session = client.get(f"/api/v1/sessions/{sid}").json()
    assert session["status"] == "processed"


def test_offset_mismatch_returns_409_and_resumes(
    client: TestClient, logs_fixtures_dir: Path
) -> None:
    """Un chunk rejoué est refusé avec l'offset courant ; la reprise passe."""
    content = (logs_fixtures_dir / "apache_combined_sample.log").read_bytes()
    sid = _create_session(client)
    uid = _create_upload(client, sid, content)

    half = len(content) // 2
    assert _put_chunk(client, sid, uid, content[:half], 0).status_code == 200
    # Rejoue le même chunk (le client a perdu la réponse) : 409.
    res = _put_chunk(client, sid, uid, content[:half], 0)
    assert res.status_code == 409
    assert f"server at {half}" in res.text
    # Reprise à l'offset annoncé.
    assert _put_chunk(client, sid, uid, content[half:], half).status_code == 200
    assert client.post(f"/api/v1/sessions/{sid}/uploads/{uid}/complete").status_code == 202


def test_complete_incomplete_upload_is_409(client: TestClient) -> None:
    content = b'127.0.0.1 - - [10/Apr/2026:09:00:00 +0000] "GET / HTTP/1.1" 200 10\n'
    sid = _create_session(client)
    uid = _create_upload(client, sid, content)
    assert _put_chunk(client, sid, uid, content[:10], 0).status_code == 200

    res = client.post(f"/api/v1/sessions/{sid}/uploads/{uid}/complete")
    assert res.status_code == 409
    assert "incomplete" in res.text


def test_cancel_leaves_session_intact(client: TestClient) -> None:
    """Annulation propre : .part supprimé, aucun job, session inchangée."""
    content = b"x" * 1024
    sid = _create_session(client)
    uid = _create_upload(client, sid, content)
    assert _put_chunk(client, sid, uid, content[:512], 0).status_code == 200

    part = upload_staging_dir() / f"{sid}_{uid}.part"
    assert part.exists()

    res = client.delete(f"/api/v1/sessions/{sid}/uploads/{uid}")
    assert res.status_code == 204
    assert not part.exists()

    probe = client.get(f"/api/v1/sessions/{sid}/uploads/{uid}").json()
    assert probe["status"] == "cancelled"
    # La session n'a jamais quitté son état initial : pas de session partielle.
    session = client.get(f"/api/v1/sessions/{sid}").json()
    assert session["status"] == "created"
    # Un chunk sur un upload annulé est refusé.
    assert _put_chunk(client, sid, uid, content[512:], 512).status_code == 409


def test_complete_twice_is_409(client: TestClient, logs_fixtures_dir: Path) -> None:
    content = (logs_fixtures_dir / "apache_combined_sample.log").read_bytes()
    sid = _create_session(client)
    uid = _create_upload(client, sid, content)
    assert _put_chunk(client, sid, uid, content, 0).status_code == 200
    assert client.post(f"/api/v1/sessions/{sid}/uploads/{uid}/complete").status_code == 202
    res = client.post(f"/api/v1/sessions/{sid}/uploads/{uid}/complete")
    assert res.status_code == 409


def test_denied_extension_is_415(client: TestClient) -> None:
    sid = _create_session(client)
    res = client.post(
        f"/api/v1/sessions/{sid}/uploads",
        json={"file_name": "report.pdf", "size_bytes": 100},
    )
    assert res.status_code == 415


def test_chunk_beyond_declared_size_is_413(client: TestClient) -> None:
    """Un client qui envoie plus que size_bytes déclaré est coupé net."""
    sid = _create_session(client)
    uid = _create_upload(client, sid, b"x" * 100)
    res = _put_chunk(client, sid, uid, b"y" * 200, 0)
    assert res.status_code == 413
    # Le fichier est tronqué à l'offset cohérent : la reprise reste possible.
    probe = client.get(f"/api/v1/sessions/{sid}/uploads/{uid}").json()
    assert probe["received_bytes"] == 0


def test_unknown_upload_is_404(client: TestClient) -> None:
    sid = _create_session(client)
    assert client.get(f"/api/v1/sessions/{sid}/uploads/does-not-exist").status_code == 404
