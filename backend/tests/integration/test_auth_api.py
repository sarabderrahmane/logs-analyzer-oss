"""T-B-50 — Tests d'intégration ``/api/v1/auth/*`` + middleware Bearer JWT."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

# NB: on n'importe pas ``logs_analyzer.main.create_app`` au top — cela
# déclencherait la construction de ``celery_app`` AVANT que les fixtures
# ``tmp_data_dir`` n'aient posé ``CELERY_TASK_ALWAYS_EAGER=true``. Résultat :
# tous les tests d'autres fichiers qui suivent verraient Celery en mode
# non-eager (les ``.delay()`` resteraient en "queued" sans tourner sync).
# On l'importe à l'intérieur des fixtures, comme ``conftest.py::client``.
from logs_analyzer.config import get_settings
from logs_analyzer.services.auth_service import hash_password

_TEST_SECRET = "y" * 48
_ADMIN_EMAIL = "admin@example.com"
_ADMIN_PASSWORD = "correct horse battery staple"


@pytest.fixture()
def auth_client(monkeypatch: pytest.MonkeyPatch, tmp_data_dir) -> Iterator[TestClient]:
    """TestClient avec auth configurée mais ``auth_required=False`` — permet
    de tester les endpoints ``/auth/*`` sans devoir injecter un header.
    """
    from logs_analyzer.main import create_app

    monkeypatch.setenv("JWT_SECRET", _TEST_SECRET)
    monkeypatch.setenv("ADMIN_EMAIL", _ADMIN_EMAIL)
    monkeypatch.setenv("ADMIN_PASSWORD_ARGON2", hash_password(_ADMIN_PASSWORD))
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()


@pytest.fixture()
def auth_required_client(monkeypatch: pytest.MonkeyPatch, tmp_data_dir) -> Iterator[TestClient]:
    """Idem mais avec ``auth_required=True`` — exerce le middleware."""
    from logs_analyzer.main import create_app

    monkeypatch.setenv("JWT_SECRET", _TEST_SECRET)
    monkeypatch.setenv("ADMIN_EMAIL", _ADMIN_EMAIL)
    monkeypatch.setenv("ADMIN_PASSWORD_ARGON2", hash_password(_ADMIN_PASSWORD))
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# /auth/login
# ---------------------------------------------------------------------------


def test_login_returns_token_pair(auth_client: TestClient) -> None:
    res = auth_client.post(
        "/api/v1/auth/login",
        json={"email": _ADMIN_EMAIL, "password": _ADMIN_PASSWORD},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["token_type"] == "bearer"
    assert body["role"] == "admin"
    assert body["access_token"] and body["refresh_token"]
    assert body["access_token"] != body["refresh_token"]


def test_login_wrong_password_returns_401(auth_client: TestClient) -> None:
    res = auth_client.post(
        "/api/v1/auth/login",
        json={"email": _ADMIN_EMAIL, "password": "wrong"},
    )
    assert res.status_code == 401
    body = res.json()
    assert body["code"] == "unauthorized"
    assert "invalid credentials" in body["message"].lower()


def test_login_wrong_email_returns_401(auth_client: TestClient) -> None:
    res = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "someone-else@example.com", "password": _ADMIN_PASSWORD},
    )
    assert res.status_code == 401


def test_login_503_when_not_configured(monkeypatch: pytest.MonkeyPatch, tmp_data_dir) -> None:
    from logs_analyzer.main import create_app

    monkeypatch.setenv("JWT_SECRET", "")
    monkeypatch.setenv("ADMIN_EMAIL", "")
    monkeypatch.setenv("ADMIN_PASSWORD_ARGON2", "")
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as c:
        res = c.post(
            "/api/v1/auth/login",
            json={"email": "x@y.z", "password": "p"},
        )
    get_settings.cache_clear()
    assert res.status_code == 503
    assert "not configured" in res.json()["detail"].lower()


# ---------------------------------------------------------------------------
# /auth/refresh
# ---------------------------------------------------------------------------


def test_refresh_rotates_and_issues_new_pair(auth_client: TestClient) -> None:
    """``/refresh`` retourne maintenant une paire **complète** (access +
    refresh) et révoque l'ancien refresh — rotation."""
    login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": _ADMIN_EMAIL, "password": _ADMIN_PASSWORD},
    ).json()
    res = auth_client.post("/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]})
    assert res.status_code == 200
    body = res.json()
    assert body["token_type"] == "bearer"
    assert body["role"] == "admin"
    assert body["access_token"]
    assert body["refresh_token"]
    # Le nouveau refresh est distinct de l'ancien (rotation effective).
    assert body["refresh_token"] != login["refresh_token"]


def test_refresh_reusing_old_token_is_rejected(auth_client: TestClient) -> None:
    """Replay detection : utiliser un refresh déjà consommé renvoie 401.
    Protège contre le vol de refresh — l'attaquant qui rejoue déclenche un
    refus visible."""
    login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": _ADMIN_EMAIL, "password": _ADMIN_PASSWORD},
    ).json()
    first = auth_client.post("/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]})
    assert first.status_code == 200
    # On rejoue l'ancien token — doit être 401.
    replay = auth_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]}
    )
    assert replay.status_code == 401


def test_refresh_chain_works_across_multiple_rotations(
    auth_client: TestClient,
) -> None:
    """Le nouveau refresh doit lui-même être utilisable, et ainsi de
    suite. Chaque rotation invalide la précédente mais valide la suivante."""
    login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": _ADMIN_EMAIL, "password": _ADMIN_PASSWORD},
    ).json()
    current = login["refresh_token"]
    for _ in range(3):
        res = auth_client.post("/api/v1/auth/refresh", json={"refresh_token": current})
        assert res.status_code == 200, res.json()
        current = res.json()["refresh_token"]
    # Le tout dernier reste utilisable.
    final = auth_client.post("/api/v1/auth/refresh", json={"refresh_token": current})
    assert final.status_code == 200


def test_refresh_rejects_access_token(auth_client: TestClient) -> None:
    """Un access JWT envoyé sur /refresh doit être rejeté — sinon on
    accepterait une rotation infinie sur un token court."""
    login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": _ADMIN_EMAIL, "password": _ADMIN_PASSWORD},
    ).json()
    res = auth_client.post("/api/v1/auth/refresh", json={"refresh_token": login["access_token"]})
    assert res.status_code == 401


def test_refresh_rejects_garbage(auth_client: TestClient) -> None:
    res = auth_client.post("/api/v1/auth/refresh", json={"refresh_token": "not.a.jwt"})
    assert res.status_code == 401


# ---------------------------------------------------------------------------
# /auth/logout
# ---------------------------------------------------------------------------


def test_logout_revokes_refresh_token(auth_client: TestClient) -> None:
    """``/logout`` doit révoquer le refresh côté serveur : un /refresh
    ultérieur avec le même token renvoie 401 — pas juste "logout local au
    navigateur"."""
    login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": _ADMIN_EMAIL, "password": _ADMIN_PASSWORD},
    ).json()
    res = auth_client.post("/api/v1/auth/logout", json={"refresh_token": login["refresh_token"]})
    assert res.status_code == 204

    # Le refresh ne marche plus.
    replay = auth_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]}
    )
    assert replay.status_code == 401


def test_logout_is_idempotent(auth_client: TestClient) -> None:
    """Un second /logout sur le même token ne doit pas planter — le
    frontend peut spam le bouton ou retry sur erreur réseau sans qu'on
    leak une 4xx visible côté UI."""
    login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": _ADMIN_EMAIL, "password": _ADMIN_PASSWORD},
    ).json()
    first = auth_client.post("/api/v1/auth/logout", json={"refresh_token": login["refresh_token"]})
    assert first.status_code == 204
    second = auth_client.post("/api/v1/auth/logout", json={"refresh_token": login["refresh_token"]})
    assert second.status_code == 204


def test_logout_garbage_token_is_204(auth_client: TestClient) -> None:
    """Un token mal formé / inconnu doit aussi renvoyer 204 — on n'expose
    pas d'oracle pour distinguer "token connu mais expiré" de "token
    bidon" sur le chemin logout."""
    res = auth_client.post("/api/v1/auth/logout", json={"refresh_token": "not.a.jwt"})
    assert res.status_code == 204


# ---------------------------------------------------------------------------
# /auth/me
# ---------------------------------------------------------------------------


def test_me_with_valid_bearer(auth_client: TestClient) -> None:
    login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": _ADMIN_EMAIL, "password": _ADMIN_PASSWORD},
    ).json()
    res = auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {login['access_token']}"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["email"] == _ADMIN_EMAIL
    assert body["role"] == "admin"


def test_me_without_bearer_returns_401(auth_client: TestClient) -> None:
    res = auth_client.get("/api/v1/auth/me")
    assert res.status_code == 401


def test_me_with_refresh_token_is_rejected(auth_client: TestClient) -> None:
    login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": _ADMIN_EMAIL, "password": _ADMIN_PASSWORD},
    ).json()
    res = auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {login['refresh_token']}"},
    )
    assert res.status_code == 401


def test_me_with_expired_token_returns_401(auth_client: TestClient) -> None:
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": _ADMIN_EMAIL,
        "role": "admin",
        "kind": "access",
        "iat": int((now - timedelta(hours=2)).timestamp()),
        "exp": int((now - timedelta(hours=1)).timestamp()),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
    }
    expired = jwt.encode(payload, _TEST_SECRET, algorithm="HS256")
    res = auth_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert res.status_code == 401


# ---------------------------------------------------------------------------
# Middleware : Bearer JWT accepté en plus de X-API-Key
# ---------------------------------------------------------------------------


def test_middleware_accepts_bearer_jwt(auth_required_client: TestClient) -> None:
    """Avec AUTH_REQUIRED=true et un Bearer JWT valide, une route protégée
    (ici /api/v1/sessions) doit répondre sans 401."""
    login = auth_required_client.post(
        "/api/v1/auth/login",
        json={"email": _ADMIN_EMAIL, "password": _ADMIN_PASSWORD},
    ).json()
    res = auth_required_client.get(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {login['access_token']}"},
    )
    assert res.status_code == 200


def test_middleware_rejects_invalid_bearer_without_fallback(
    auth_required_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un Bearer pourri ne doit PAS fallback sur API key — un client mal
    configuré croirait qu'il s'authentifie en JWT, on lui dit 401 net."""
    # Même avec une API key valide configurée, le mauvais Bearer écrase.
    monkeypatch.setenv("API_KEYS", '["sk-test-static"]')
    get_settings.cache_clear()
    res = auth_required_client.get(
        "/api/v1/sessions",
        headers={
            "Authorization": "Bearer not.a.real.jwt",
            "X-API-Key": "sk-test-static",
        },
    )
    assert res.status_code == 401
    assert "invalid bearer" in res.json()["detail"].lower()


def test_middleware_login_endpoint_always_public(
    auth_required_client: TestClient,
) -> None:
    """Sans header, /auth/login doit rester joignable — sinon impossible de
    récupérer un token."""
    res = auth_required_client.post(
        "/api/v1/auth/login",
        json={"email": _ADMIN_EMAIL, "password": _ADMIN_PASSWORD},
    )
    assert res.status_code == 200


def test_logout_is_reachable_without_bearer_in_auth_required_mode(
    auth_required_client: TestClient,
) -> None:
    """Régression bug_001 (ultrareview) — ``/auth/logout`` doit être whitelist
    par le middleware (comme ``/auth/login`` et ``/auth/refresh``), sinon
    ``AUTH_REQUIRED=true`` rejette en 401 *avant* que le handler ne révoque
    le JTI : la garantie "logout révoque côté serveur" devient cosmétique.

    On vérifie aussi que le refresh associé est bien rejeté ensuite — bout
    en bout du contrat sécurité."""
    login = auth_required_client.post(
        "/api/v1/auth/login",
        json={"email": _ADMIN_EMAIL, "password": _ADMIN_PASSWORD},
    ).json()

    # Sans Bearer (cas typique du frontend : access expiré, on veut quand
    # même invalider le refresh).
    res = auth_required_client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": login["refresh_token"]},
    )
    assert res.status_code == 204, res.text

    replay = auth_required_client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": login["refresh_token"]},
    )
    assert replay.status_code == 401


def test_middleware_falls_back_to_api_key_when_no_bearer(
    monkeypatch: pytest.MonkeyPatch, tmp_data_dir
) -> None:
    """Sans Bearer mais avec X-API-Key valide, l'accès reste accordé."""
    from logs_analyzer.main import create_app

    monkeypatch.setenv("JWT_SECRET", _TEST_SECRET)
    monkeypatch.setenv("ADMIN_EMAIL", _ADMIN_EMAIL)
    monkeypatch.setenv("ADMIN_PASSWORD_ARGON2", hash_password(_ADMIN_PASSWORD))
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("API_KEYS", '["sk-static-allowed"]')
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as c:
        res = c.get("/api/v1/sessions", headers={"X-API-Key": "sk-static-allowed"})
    get_settings.cache_clear()
    assert res.status_code == 200


# ---------------------------------------------------------------------------
# /auth/users (admin-only) — multi-users
# ---------------------------------------------------------------------------


def _login_admin(client: TestClient) -> str:
    """Helper : login env-admin, retourne le Bearer."""
    res = client.post(
        "/api/v1/auth/login",
        json={"email": _ADMIN_EMAIL, "password": _ADMIN_PASSWORD},
    )
    assert res.status_code == 200, res.json()
    return res.json()["access_token"]


def test_users_endpoints_require_admin_token(auth_client: TestClient) -> None:
    """Sans Bearer, /auth/users → 401. Avec un token non-admin → 403."""
    res_no_token = auth_client.get("/api/v1/auth/users")
    assert res_no_token.status_code == 401

    # Token forgé avec role=viewer : on le crée d'abord en DB via l'admin
    # env, puis on login en tant que viewer.
    admin_token = _login_admin(auth_client)
    create_res = auth_client.post(
        "/api/v1/auth/users",
        json={"email": "viewer@example.com", "password": "viewerpass", "role": "viewer"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert create_res.status_code == 201

    viewer_login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@example.com", "password": "viewerpass"},
    )
    viewer_token = viewer_login.json()["access_token"]
    res_viewer = auth_client.get(
        "/api/v1/auth/users",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert res_viewer.status_code == 403


def test_create_list_delete_user_lifecycle(auth_client: TestClient) -> None:
    admin_token = _login_admin(auth_client)
    h = {"Authorization": f"Bearer {admin_token}"}

    # GET initial : aucun user en DB (l'admin env n'est pas en DB).
    initial = auth_client.get("/api/v1/auth/users", headers=h)
    assert initial.status_code == 200
    assert initial.json() == []

    # POST : crée Alice
    res = auth_client.post(
        "/api/v1/auth/users",
        json={"email": "alice@example.com", "password": "alicepass", "role": "editor"},
        headers=h,
    )
    assert res.status_code == 201
    body = res.json()
    assert body["email"] == "alice@example.com"
    assert body["role"] == "editor"
    assert body["enabled"] is True
    assert "password" not in body and "password_argon2" not in body
    alice_id = body["id"]

    # GET liste : retrouve Alice
    listed = auth_client.get("/api/v1/auth/users", headers=h).json()
    assert len(listed) == 1
    assert listed[0]["id"] == alice_id

    # DELETE Alice
    del_res = auth_client.delete(f"/api/v1/auth/users/{alice_id}", headers=h)
    assert del_res.status_code == 204

    # GET après suppression : vide à nouveau
    assert auth_client.get("/api/v1/auth/users", headers=h).json() == []


def test_create_user_rejects_duplicate_email(auth_client: TestClient) -> None:
    h = {"Authorization": f"Bearer {_login_admin(auth_client)}"}
    auth_client.post(
        "/api/v1/auth/users",
        json={"email": "dup@example.com", "password": "passpass", "role": "viewer"},
        headers=h,
    )
    res2 = auth_client.post(
        "/api/v1/auth/users",
        json={"email": "DUP@example.com", "password": "otherlongpass", "role": "viewer"},
        headers=h,
    )
    assert res2.status_code == 409


def test_create_user_rejects_invalid_role(auth_client: TestClient) -> None:
    h = {"Authorization": f"Bearer {_login_admin(auth_client)}"}
    res = auth_client.post(
        "/api/v1/auth/users",
        json={"email": "x@y.com", "password": "passpass", "role": "superadmin"},
        headers=h,
    )
    assert res.status_code == 422


def test_patch_user_role_changes_role_and_takes_effect_on_next_refresh(
    auth_client: TestClient,
) -> None:
    """``PATCH /auth/users/{id}/role`` change le rôle en DB. Le prochain
    ``/auth/refresh`` du user concerné émet une paire avec le nouveau
    rôle (cf. ``rotate_refresh_token`` qui revalide ``user.role``)."""
    h = {"Authorization": f"Bearer {_login_admin(auth_client)}"}
    created = auth_client.post(
        "/api/v1/auth/users",
        json={"email": "promo@example.com", "password": "passpass", "role": "viewer"},
        headers=h,
    ).json()

    # Viewer login → token role=viewer.
    login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "promo@example.com", "password": "passpass"},
    ).json()
    assert login["role"] == "viewer"

    # Admin promote viewer → editor.
    patched = auth_client.patch(
        f"/api/v1/auth/users/{created['id']}/role",
        json={"role": "editor"},
        headers=h,
    )
    assert patched.status_code == 200, patched.json()
    assert patched.json()["role"] == "editor"

    # Le refresh du user picks up le nouveau rôle.
    rotated = auth_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]}
    ).json()
    assert rotated["role"] == "editor"


def test_patch_user_role_rejects_unknown_role(auth_client: TestClient) -> None:
    h = {"Authorization": f"Bearer {_login_admin(auth_client)}"}
    created = auth_client.post(
        "/api/v1/auth/users",
        json={"email": "bad-role@example.com", "password": "passpass", "role": "viewer"},
        headers=h,
    ).json()
    res = auth_client.patch(
        f"/api/v1/auth/users/{created['id']}/role",
        json={"role": "superadmin"},
        headers=h,
    )
    assert res.status_code == 422


def test_patch_user_role_requires_admin(auth_client: TestClient) -> None:
    h = {"Authorization": f"Bearer {_login_admin(auth_client)}"}
    target = auth_client.post(
        "/api/v1/auth/users",
        json={"email": "target@example.com", "password": "passpass", "role": "viewer"},
        headers=h,
    ).json()
    # Un editor essaie de changer le rôle d'un autre user → 403.
    auth_client.post(
        "/api/v1/auth/users",
        json={"email": "mallory@example.com", "password": "passpass", "role": "editor"},
        headers=h,
    )
    mallory = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "mallory@example.com", "password": "passpass"},
    ).json()
    res = auth_client.patch(
        f"/api/v1/auth/users/{target['id']}/role",
        json={"role": "admin"},
        headers={"Authorization": f"Bearer {mallory['access_token']}"},
    )
    assert res.status_code == 403


def test_revoke_sessions_invalidates_all_refresh_tokens(
    auth_client: TestClient,
) -> None:
    """``POST /auth/users/{id}/revoke-sessions`` force-logout : tous les
    refresh tokens du user ciblé sont révoqués immédiatement, et
    ``/auth/refresh`` renvoie 401 même quelques secondes après."""
    h = {"Authorization": f"Bearer {_login_admin(auth_client)}"}
    created = auth_client.post(
        "/api/v1/auth/users",
        json={"email": "session-cut@example.com", "password": "passpass", "role": "viewer"},
        headers=h,
    ).json()

    # Deux sessions ouvertes (deux logins → deux refresh tokens).
    s1 = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "session-cut@example.com", "password": "passpass"},
    ).json()
    s2 = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "session-cut@example.com", "password": "passpass"},
    ).json()

    # Admin coupe tout.
    res = auth_client.post(
        f"/api/v1/auth/users/{created['id']}/revoke-sessions",
        headers=h,
    )
    assert res.status_code == 200, res.json()
    assert res.json()["revoked"] == 2

    # Les deux refresh sont morts.
    for s in (s1, s2):
        replay = auth_client.post(
            "/api/v1/auth/refresh", json={"refresh_token": s["refresh_token"]}
        )
        assert replay.status_code == 401, replay.json()

    # Idempotent : un 2e appel renvoie 200 avec revoked=0.
    res2 = auth_client.post(
        f"/api/v1/auth/users/{created['id']}/revoke-sessions",
        headers=h,
    )
    assert res2.status_code == 200
    assert res2.json()["revoked"] == 0


def test_revoke_sessions_requires_admin(auth_client: TestClient) -> None:
    h = {"Authorization": f"Bearer {_login_admin(auth_client)}"}
    target = auth_client.post(
        "/api/v1/auth/users",
        json={"email": "rev-target@example.com", "password": "passpass", "role": "viewer"},
        headers=h,
    ).json()
    auth_client.post(
        "/api/v1/auth/users",
        json={"email": "rev-attacker@example.com", "password": "passpass", "role": "editor"},
        headers=h,
    )
    attacker = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "rev-attacker@example.com", "password": "passpass"},
    ).json()
    res = auth_client.post(
        f"/api/v1/auth/users/{target['id']}/revoke-sessions",
        headers={"Authorization": f"Bearer {attacker['access_token']}"},
    )
    assert res.status_code == 403


def test_revoke_sessions_404_on_unknown_user(auth_client: TestClient) -> None:
    h = {"Authorization": f"Bearer {_login_admin(auth_client)}"}
    res = auth_client.post(
        "/api/v1/auth/users/00000000-0000-0000-0000-000000000000/revoke-sessions",
        headers=h,
    )
    assert res.status_code == 404


def test_db_user_can_login_and_overrides_env_admin_when_email_matches(
    auth_client: TestClient,
) -> None:
    """Un user créé en DB peut login. Si son email matche l'env admin, il
    prime (la table DB est source of truth)."""
    h = {"Authorization": f"Bearer {_login_admin(auth_client)}"}
    # Crée un user avec le même email que l'env admin mais password différent
    auth_client.post(
        "/api/v1/auth/users",
        json={"email": _ADMIN_EMAIL, "password": "db-password", "role": "admin"},
        headers=h,
    )
    # Login avec le password DB → OK
    db_login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": _ADMIN_EMAIL, "password": "db-password"},
    )
    assert db_login.status_code == 200
    # Login avec l'ancien password env → 401 (la DB a pris le dessus)
    env_login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": _ADMIN_EMAIL, "password": _ADMIN_PASSWORD},
    )
    assert env_login.status_code == 401


def test_disabled_user_cannot_login(auth_client: TestClient) -> None:
    h = {"Authorization": f"Bearer {_login_admin(auth_client)}"}
    create = auth_client.post(
        "/api/v1/auth/users",
        json={"email": "off@example.com", "password": "passpass", "role": "viewer"},
        headers=h,
    ).json()
    # Désactive
    patch = auth_client.patch(
        f"/api/v1/auth/users/{create['id']}/enabled",
        json={"enabled": False},
        headers=h,
    )
    assert patch.status_code == 200
    assert patch.json()["enabled"] is False
    # Login refusé
    login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "off@example.com", "password": "passpass"},
    )
    assert login.status_code == 401


def test_change_user_password(auth_client: TestClient) -> None:
    h = {"Authorization": f"Bearer {_login_admin(auth_client)}"}
    user = auth_client.post(
        "/api/v1/auth/users",
        json={"email": "pwd@example.com", "password": "oldpass1", "role": "viewer"},
        headers=h,
    ).json()
    # Change le password
    patch = auth_client.patch(
        f"/api/v1/auth/users/{user['id']}/password",
        json={"password": "newpass2"},
        headers=h,
    )
    assert patch.status_code == 200
    # Ancien refusé
    assert (
        auth_client.post(
            "/api/v1/auth/login",
            json={"email": "pwd@example.com", "password": "oldpass1"},
        ).status_code
        == 401
    )
    # Nouveau accepté
    assert (
        auth_client.post(
            "/api/v1/auth/login",
            json={"email": "pwd@example.com", "password": "newpass2"},
        ).status_code
        == 200
    )


def test_delete_nonexistent_user_returns_404(auth_client: TestClient) -> None:
    h = {"Authorization": f"Bearer {_login_admin(auth_client)}"}
    res = auth_client.delete("/api/v1/auth/users/nonexistent-uuid", headers=h)
    assert res.status_code == 404
