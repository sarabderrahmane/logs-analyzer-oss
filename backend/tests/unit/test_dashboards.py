"""Unit tests pour la persistence dashboards (Phase G)."""

from __future__ import annotations

import pytest

from logs_analyzer.services.dashboards import (
    create_dashboard,
    delete_dashboard,
    get_by_share_token,
    get_dashboard,
    list_dashboards,
    revoke_share_token,
    rotate_share_token,
    update_dashboard,
)


def test_create_get_dashboard(tmp_data_dir) -> None:
    d = create_dashboard(name="Mon dashboard", layout={"widgets": []})
    assert d.id
    assert d.share_token is None
    assert d.layout == {"widgets": []}
    fetched = get_dashboard(d.id)
    assert fetched is not None
    assert fetched.name == "Mon dashboard"


def test_create_requires_name(tmp_data_dir) -> None:
    with pytest.raises(ValueError):
        create_dashboard(name=" ")


def test_list_filtered_by_session(tmp_data_dir) -> None:
    create_dashboard(name="A", session_id="s1")
    create_dashboard(name="B", session_id="s2")
    create_dashboard(name="C", session_id="s1")
    rows = list_dashboards(session_id="s1")
    assert len(rows) == 2
    assert all(r.session_id == "s1" for r in rows)


def test_update_layout_changes_payload(tmp_data_dir) -> None:
    d = create_dashboard(name="A", layout={"v": 1})
    upd = update_dashboard(d.id, layout={"v": 2, "widgets": ["a", "b"]})
    assert upd is not None
    assert upd.layout == {"v": 2, "widgets": ["a", "b"]}


def test_update_invalid_field_raises(tmp_data_dir) -> None:
    d = create_dashboard(name="A")
    with pytest.raises(ValueError):
        update_dashboard(d.id, share_token="hacked")


def test_delete_dashboard(tmp_data_dir) -> None:
    d = create_dashboard(name="A")
    assert delete_dashboard(d.id) is True
    assert get_dashboard(d.id) is None
    assert delete_dashboard(d.id) is False


def test_rotate_and_revoke_share_token(tmp_data_dir) -> None:
    d = create_dashboard(name="Public dash")
    assert d.share_token is None

    after_rotate = rotate_share_token(d.id)
    assert after_rotate is not None
    assert after_rotate.share_token is not None
    assert len(after_rotate.share_token) >= 32

    by_token = get_by_share_token(after_rotate.share_token)
    assert by_token is not None
    assert by_token.id == d.id

    # Rotate change le token
    after_second = rotate_share_token(d.id)
    assert after_second is not None
    assert after_second.share_token != after_rotate.share_token
    # L'ancien token n'est plus valide
    assert get_by_share_token(after_rotate.share_token) is None

    # Revoke supprime le token
    revoked = revoke_share_token(d.id)
    assert revoked is not None
    assert revoked.share_token is None
    assert get_by_share_token(after_second.share_token) is None


def test_get_by_share_token_too_short_returns_none(tmp_data_dir) -> None:
    assert get_by_share_token("short") is None
    assert get_by_share_token("") is None


def test_layout_persists_complex_structure(tmp_data_dir) -> None:
    layout = {
        "widgets": [
            {"id": "w1", "type": "kpi", "x": 0, "y": 0},
            {"id": "w2", "type": "timeline", "x": 1, "y": 0},
        ],
        "filters": {"bot_family": "googlebot"},
    }
    d = create_dashboard(name="x", layout=layout)
    fetched = get_dashboard(d.id)
    assert fetched is not None
    assert fetched.layout == layout
