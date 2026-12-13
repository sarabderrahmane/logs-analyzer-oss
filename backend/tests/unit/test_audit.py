"""Tests T-B-15 : audit log SQLite."""

from __future__ import annotations

from pathlib import Path

import pytest

from logs_analyzer import audit


def test_init_creates_table(tmp_data_dir: Path) -> None:
    audit.init_audit_db()
    rows = audit.query()
    assert rows == []


def test_record_appears_in_query(tmp_data_dir: Path) -> None:
    audit.record(
        action="session.create",
        target_type="session",
        target_id="abc",
        payload={"label": "test"},
    )
    rows = audit.query()
    assert len(rows) == 1
    r = rows[0]
    assert r["action"] == "session.create"
    assert r["target_type"] == "session"
    assert r["target_id"] == "abc"
    assert r["actor"] == "anonymous"
    assert "test" in r["payload_json"]


def test_query_filters(tmp_data_dir: Path) -> None:
    audit.record(action="a.create", target_type="a", target_id="1")
    audit.record(action="a.delete", target_type="a", target_id="1")
    audit.record(action="b.create", target_type="b", target_id="2")

    assert len(audit.query(action="a.create")) == 1
    assert len(audit.query(target_type="a")) == 2
    assert len(audit.query(target_id="1")) == 2
    assert len(audit.query(actor="anonymous")) == 3


def test_query_pagination(tmp_data_dir: Path) -> None:
    for i in range(10):
        audit.record(action="x", target_type="t", target_id=str(i))
    page1 = audit.query(limit=3, offset=0)
    page2 = audit.query(limit=3, offset=3)
    assert len(page1) == 3
    assert len(page2) == 3
    # Ordre antichronologique → page1 contient les target_id les plus récents
    ids_p1 = {r["target_id"] for r in page1}
    ids_p2 = {r["target_id"] for r in page2}
    assert ids_p1.isdisjoint(ids_p2)


def test_record_does_not_raise_on_payload_with_complex_types(
    tmp_data_dir: Path,
) -> None:
    """`default=str` permet de sérialiser datetime, UUID, etc. sans erreur."""
    import uuid
    from datetime import UTC, datetime

    audit.record(
        action="x",
        target_type="t",
        payload={
            "ts": datetime.now(UTC),
            "uuid": uuid.uuid4(),
            "nested": {"k": [1, 2, 3]},
        },
    )
    rows = audit.query()
    assert len(rows) == 1


@pytest.mark.parametrize(
    "missing",
    [
        {"action": "x", "target_type": "t"},  # OK minimal
        {"action": "x", "target_type": "t", "target_id": None},
    ],
)
def test_record_minimal(tmp_data_dir: Path, missing: dict[str, object]) -> None:
    audit.record(**missing)  # type: ignore[arg-type]
    rows = audit.query()
    assert len(rows) == 1


# ---------------------------------------------------------------------------
# Phase 4.2 — attribution de l'acteur via le contexte auth
# ---------------------------------------------------------------------------


def test_record_uses_current_actor_contextvar(tmp_data_dir: Path) -> None:
    """Sans actor explicite, record() lit ``current_actor`` (posé par le
    middleware auth pour la requête courante)."""
    token = audit.current_actor.set("user:admin@example.com")
    try:
        audit.record(action="session.delete", target_type="session", target_id="s1")
    finally:
        audit.current_actor.reset(token)
    rows = audit.query()
    assert rows[0]["actor"] == "user:admin@example.com"


def test_record_explicit_actor_wins(tmp_data_dir: Path) -> None:
    token = audit.current_actor.set("user:someone@example.com")
    try:
        audit.record(action="x", target_type="t", actor="system:celery")
    finally:
        audit.current_actor.reset(token)
    rows = audit.query()
    assert rows[0]["actor"] == "system:celery"


@pytest.mark.parametrize(
    ("principal", "expected"),
    [
        (None, "anonymous"),
        (
            {"kind": "jwt", "subject": "admin@example.com", "role": "admin"},
            "user:admin@example.com",
        ),
        ({"kind": "jwt", "subject": None}, "user:unknown"),
        ({"kind": "project_api_key", "api_key_id": "k-42"}, "api_key:k-42"),
        ({"kind": "static_api_key"}, "api_key:static"),
        ({"kind": "exotic"}, "anonymous"),
    ],
)
def test_actor_from_principal(principal: dict | None, expected: str) -> None:
    assert audit.actor_from_principal(principal) == expected


def test_record_failure_increments_counter(
    tmp_data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un échec d'écriture est compté (Prometheus) et loggué, pas avalé."""
    import sqlite3

    before = audit.audit_write_failures_total._value.get()

    def _boom() -> None:
        raise sqlite3.OperationalError("disk full")

    monkeypatch.setattr(audit, "init_audit_db", _boom)
    audit.record(action="x", target_type="t")  # ne doit pas lever
    assert audit.audit_write_failures_total._value.get() == before + 1
