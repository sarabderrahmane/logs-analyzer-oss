"""Phase 4.1 — sémantique de ``require_scope`` / ``require_global_admin``.

Doit répliquer exactement les helpers in-handler historiques
(``principal_has_scope``) : clé statique = passe-partout, ``*`` et
wildcard de namespace acceptés, 403 sinon.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import HTTPException

from logs_analyzer.api._rbac import require_global_admin, require_scope


class _FakeRequest:
    def __init__(self, principal: dict[str, Any] | None) -> None:
        self.scope: dict[str, Any] = {}
        if principal is not None:
            self.scope["logs_analyzer.principal"] = principal


@pytest.fixture()
def _auth_on(monkeypatch: pytest.MonkeyPatch, tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    from logs_analyzer import config as config_mod

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    config_mod.get_settings.cache_clear()


def _check(scope_req: str, principal: dict[str, Any] | None) -> Any:
    dep = require_scope(scope_req)
    return dep(_FakeRequest(principal))  # type: ignore[arg-type]


def test_dev_mode_bypasses(tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    # AUTH_REQUIRED=false (défaut fixtures) → pass sans principal.
    assert _check("alert:write", None) is None


def test_static_key_passes(_auth_on: None) -> None:
    p = {"kind": "static_api_key", "scopes": {"*"}}
    assert _check("alert:write", p) == p


def test_jwt_admin_star_scope_passes(_auth_on: None) -> None:
    p = {"kind": "jwt", "role": "admin", "scopes": {"*"}}
    assert _check("dashboard:write", p) == p


def test_project_key_exact_scope_passes(_auth_on: None) -> None:
    p = {"kind": "project_api_key", "project_id": "p1", "scopes": {"alert:write"}}
    assert _check("alert:write", p) == p


def test_project_key_namespace_wildcard_passes(_auth_on: None) -> None:
    p = {"kind": "project_api_key", "project_id": "p1", "scopes": {"alert:*"}}
    assert _check("alert:write", p) == p


def test_missing_scope_403(_auth_on: None) -> None:
    p = {"kind": "jwt", "role": "viewer", "scopes": {"session:read"}}
    with pytest.raises(HTTPException) as exc:
        _check("alert:write", p)
    assert exc.value.status_code == 403
    assert "alert:write" in exc.value.detail


def test_any_of_multiple_scopes(_auth_on: None) -> None:
    p = {"kind": "project_api_key", "project_id": "p1", "scopes": {"session:read"}}
    dep = require_scope("session:write", "session:read")
    assert dep(_FakeRequest(p)) == p  # type: ignore[arg-type]


def test_require_scope_needs_at_least_one() -> None:
    with pytest.raises(ValueError):
        require_scope()


def test_global_admin_static_key_passes(_auth_on: None) -> None:
    p = {"kind": "static_api_key", "scopes": {"*"}}
    assert require_global_admin(_FakeRequest(p)) == p  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "principal",
    [
        {"kind": "jwt", "role": "admin", "scopes": {"*"}},
        {"kind": "project_api_key", "project_id": "p1", "scopes": {"*"}},
    ],
)
def test_global_admin_rejects_non_static(_auth_on: None, principal: dict[str, Any]) -> None:
    """Sémantique historique de projects._ensure_global_admin : même un JWT
    admin est refusé — la création de projet est une opération d'infra."""
    with pytest.raises(HTTPException) as exc:
        require_global_admin(_FakeRequest(principal))  # type: ignore[arg-type]
    assert exc.value.status_code == 403


def test_global_admin_dev_mode_bypasses(tmp_data_dir) -> None:  # type: ignore[no-untyped-def]
    assert require_global_admin(_FakeRequest(None)) is None  # type: ignore[arg-type]
