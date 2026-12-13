"""T-B-50 — Tests unitaires du service auth (hash + JWT + admin_login)."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest

from logs_analyzer.config import get_settings
from logs_analyzer.services.auth_service import (
    AuthError,
    admin_login,
    decode_token,
    hash_password,
    is_admin_configured,
    issue_access_token,
    issue_refresh_token,
    verify_password,
)

_TEST_SECRET = "x" * 48  # >= 32 caractères


@pytest.fixture()
def auth_env(monkeypatch: pytest.MonkeyPatch) -> str:
    """Configure JWT_SECRET + un admin avec password Argon2 connu."""
    plain = "correct horse battery staple"
    hashed = hash_password(plain)
    monkeypatch.setenv("JWT_SECRET", _TEST_SECRET)
    monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD_ARGON2", hashed)
    monkeypatch.setenv("JWT_ACCESS_TOKEN_TTL_MINUTES", "60")
    monkeypatch.setenv("JWT_REFRESH_TOKEN_TTL_DAYS", "7")
    get_settings.cache_clear()
    yield plain
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Password hashing
# ---------------------------------------------------------------------------


def test_hash_then_verify_password_roundtrip() -> None:
    h = hash_password("hunter2")
    assert h.startswith("$argon2")
    assert verify_password("hunter2", h) is True


def test_verify_password_rejects_wrong() -> None:
    h = hash_password("hunter2")
    assert verify_password("hunter3", h) is False


def test_verify_password_empty_inputs() -> None:
    h = hash_password("hunter2")
    assert verify_password("", h) is False
    assert verify_password("hunter2", "") is False


def test_verify_password_malformed_hash_is_false_not_raise() -> None:
    # Un hash mal formé (ex: stocké en clair par erreur) doit retourner False
    # plutôt que de planter — sinon un admin avec config cassée tomberait sur
    # un 500 au lieu d'un 401.
    assert verify_password("hunter2", "not-an-argon2-hash") is False


def test_hash_password_rejects_empty() -> None:
    with pytest.raises(ValueError):
        hash_password("")


# ---------------------------------------------------------------------------
# JWT issuance + decode
# ---------------------------------------------------------------------------


def test_access_token_roundtrip(auth_env: str) -> None:
    token = issue_access_token(sub="admin@example.com", role="admin")
    claims = decode_token(token, expected_kind="access")
    assert claims.sub == "admin@example.com"
    assert claims.role == "admin"
    assert claims.is_access
    assert not claims.is_refresh


def test_refresh_token_roundtrip(auth_env: str) -> None:
    token = issue_refresh_token(sub="admin@example.com", role="admin")
    claims = decode_token(token, expected_kind="refresh")
    assert claims.is_refresh


def test_decode_rejects_wrong_kind(auth_env: str) -> None:
    access = issue_access_token(sub="x@y.z", role="admin")
    with pytest.raises(AuthError, match="expected refresh"):
        decode_token(access, expected_kind="refresh")


def test_decode_rejects_tampered_signature(auth_env: str) -> None:
    token = issue_access_token(sub="x@y.z", role="admin")
    # Une signature HS256 fait 32 octets = 256 bits, encodée en 43 chars
    # base64url sans padding. Seuls les 4 bits de poids fort du dernier
    # char sont signifiants (256 mod 6 = 4) ; les 2 autres bits sont
    # padding et plusieurs chars décodent vers les mêmes bytes. On
    # perturbe donc un char en milieu de segment, où les 6 bits comptent,
    # pour garantir que la signature décodée diffère vraiment.
    head, payload, sig = token.split(".")
    assert len(sig) > 10  # défensif : on a bien une signature non triviale
    mid = len(sig) // 2
    repl = "A" if sig[mid] != "A" else "B"
    tampered = ".".join([head, payload, sig[:mid] + repl + sig[mid + 1 :]])
    assert tampered != token
    with pytest.raises(AuthError):
        decode_token(tampered)


def test_decode_rejects_expired_token(auth_env: str, monkeypatch: pytest.MonkeyPatch) -> None:
    # Forge un token avec exp dans le passé en utilisant directement PyJWT.
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": "x@y.z",
        "role": "admin",
        "kind": "access",
        "iat": int((now - timedelta(hours=2)).timestamp()),
        "exp": int((now - timedelta(hours=1)).timestamp()),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
    }
    token = jwt.encode(payload, _TEST_SECRET, algorithm="HS256")
    with pytest.raises(AuthError, match="expired"):
        decode_token(token)


def test_decode_rejects_wrong_issuer(auth_env: str) -> None:
    settings = get_settings()
    payload = {
        "sub": "x@y.z",
        "role": "admin",
        "kind": "access",
        "iat": int(time.time()),
        "exp": int(time.time()) + 3600,
        "iss": "someone-else",
        "aud": settings.jwt_audience,
    }
    token = jwt.encode(payload, _TEST_SECRET, algorithm="HS256")
    with pytest.raises(AuthError):
        decode_token(token)


def test_issue_token_without_secret_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JWT_SECRET", "")
    get_settings.cache_clear()
    try:
        with pytest.raises(AuthError, match="jwt_secret"):
            issue_access_token(sub="x@y.z", role="admin")
    finally:
        get_settings.cache_clear()


def test_settings_rejects_short_jwt_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Garde-fou opérateur : un secret non vide < 32 chars doit faire planter
    le boot, pas se contenter d'un warning. Sinon ``JWT_SECRET=changeme``
    passe en prod sans visibilité."""
    from pydantic import ValidationError

    monkeypatch.setenv("JWT_SECRET", "too-short")
    get_settings.cache_clear()
    try:
        with pytest.raises(ValidationError, match="at least 32"):
            get_settings()
    finally:
        get_settings.cache_clear()


def test_settings_accepts_empty_jwt_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Une chaîne vide reste autorisée — auth désactivée en dev. La min
    length ne s'applique que si l'opérateur fournit *quelque chose*."""
    monkeypatch.setenv("JWT_SECRET", "")
    get_settings.cache_clear()
    try:
        assert get_settings().jwt_secret == ""
    finally:
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# admin_login
# ---------------------------------------------------------------------------


def test_admin_login_success(auth_env: str) -> None:
    res = admin_login(email="admin@example.com", password=auth_env)
    assert res.role == "admin"
    # Les deux tokens doivent décoder dans leur kind respectif.
    access_claims = decode_token(res.access_token, expected_kind="access")
    refresh_claims = decode_token(res.refresh_token, expected_kind="refresh")
    assert access_claims.sub == "admin@example.com"
    assert refresh_claims.sub == "admin@example.com"


def test_admin_login_email_case_insensitive(auth_env: str) -> None:
    res = admin_login(email="ADMIN@Example.COM", password=auth_env)
    assert res.role == "admin"


def test_admin_login_wrong_password(auth_env: str) -> None:
    with pytest.raises(AuthError, match="invalid credentials"):
        admin_login(email="admin@example.com", password="wrong")


def test_admin_login_wrong_email(auth_env: str) -> None:
    with pytest.raises(AuthError, match="invalid credentials"):
        admin_login(email="someone-else@example.com", password=auth_env)


def test_admin_login_not_configured(monkeypatch: pytest.MonkeyPatch, tmp_data_dir: Path) -> None:
    """Quand ni env admin ni user DB ne sont configurés, login renvoie
    ``invalid credentials`` (pas ``not configured``) — on ne fuite pas
    l'état de configuration côté réseau."""
    monkeypatch.setenv("JWT_SECRET", _TEST_SECRET)
    monkeypatch.setenv("ADMIN_EMAIL", "")
    monkeypatch.setenv("ADMIN_PASSWORD_ARGON2", "")
    get_settings.cache_clear()
    try:
        with pytest.raises(AuthError, match="invalid credentials"):
            admin_login(email="any@any.com", password="any")
        # ``is_admin_configured`` lui-même reste honnête (utilisé en
        # interne pour le 503), mais le login externe ne reflète pas cet
        # état pour ne pas fuiter.
        assert is_admin_configured() is False
    finally:
        get_settings.cache_clear()


def test_is_admin_configured_requires_all_three(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JWT_SECRET", "")
    monkeypatch.setenv("ADMIN_EMAIL", "admin@x.com")
    monkeypatch.setenv("ADMIN_PASSWORD_ARGON2", hash_password("p"))
    get_settings.cache_clear()
    try:
        # Manque le JWT_SECRET → considéré non configuré, même si email + hash
        # sont là.
        assert is_admin_configured() is False
    finally:
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Refresh-token rotation (T-B-50 — JTI tracking en DB)
# ---------------------------------------------------------------------------


def test_refresh_token_carries_jti(auth_env: str, tmp_data_dir: Path) -> None:
    """Un refresh émis doit embarquer un JTI et l'enregistrer en DB
    comme actif."""
    from logs_analyzer.services.auth_service import _is_refresh_jti_active

    token = issue_refresh_token(sub="admin@x.com", role="admin")
    claims = decode_token(token, expected_kind="refresh")
    assert claims.jti is not None
    assert _is_refresh_jti_active(claims.jti) is True


def test_revoking_jti_invalidates_subsequent_decode(auth_env: str, tmp_data_dir: Path) -> None:
    """Une fois un JTI révoqué, ``decode_token`` doit refuser le refresh
    associé — même si la signature JWT et l'expiration sont OK."""
    from logs_analyzer.services.auth_service import revoke_refresh_jti

    token = issue_refresh_token(sub="admin@x.com", role="admin")
    claims = decode_token(token, expected_kind="refresh")
    assert claims.jti is not None
    assert revoke_refresh_jti(claims.jti) is True
    with pytest.raises(AuthError, match="revoked"):
        decode_token(token, expected_kind="refresh")


def test_revoke_returns_false_on_double_revoke(auth_env: str, tmp_data_dir: Path) -> None:
    """Le CAS sur ``revoked_at IS NULL`` doit faire que le 2e revoke retourne
    False — utile pour la détection de race en rotation concurrente."""
    from logs_analyzer.services.auth_service import revoke_refresh_jti

    token = issue_refresh_token(sub="admin@x.com", role="admin")
    claims = decode_token(token, expected_kind="refresh")
    assert claims.jti is not None
    assert revoke_refresh_jti(claims.jti) is True
    assert revoke_refresh_jti(claims.jti) is False


def test_revoke_unknown_jti_returns_false(auth_env: str, tmp_data_dir: Path) -> None:
    from logs_analyzer.services.auth_service import revoke_refresh_jti

    assert revoke_refresh_jti("nonexistent-jti") is False


def test_rotate_refresh_token_revokes_old_and_issues_new(auth_env: str, tmp_data_dir: Path) -> None:
    """Le helper ``rotate_refresh_token`` : un seul appel doit consommer
    l'ancien (impossible à réutiliser ensuite) et produire un nouveau
    refresh utilisable."""
    from logs_analyzer.services.auth_service import rotate_refresh_token

    first = issue_refresh_token(sub="admin@example.com", role="admin")
    first_claims = decode_token(first, expected_kind="refresh")

    access, new_refresh, role = rotate_refresh_token(current_token=first)
    assert role == "admin"
    assert access
    assert new_refresh != first

    # Ancien : refusé.
    with pytest.raises(AuthError):
        decode_token(first, expected_kind="refresh")

    # Nouveau : accepté, et son JTI est distinct.
    new_claims = decode_token(new_refresh, expected_kind="refresh")
    assert new_claims.jti != first_claims.jti


def test_rotate_replay_attempt_raises(auth_env: str, tmp_data_dir: Path) -> None:
    """Rejouer un refresh déjà rotaté lève — ne renvoie pas une nouvelle
    paire silencieusement."""
    from logs_analyzer.services.auth_service import rotate_refresh_token

    first = issue_refresh_token(sub="admin@example.com", role="admin")
    rotate_refresh_token(current_token=first)
    with pytest.raises(AuthError):
        rotate_refresh_token(current_token=first)


def test_rotate_rejects_disabled_user(
    auth_env: str, tmp_data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un user désactivé en DB ne doit pas pouvoir continuer à rotater
    son refresh — sinon la révocation de compte serait au mieux différée
    d'un access TTL, au pire jamais effective tant que le refresh tient.

    Belt-and-suspenders : ``set_user_enabled(False)`` cascade-révoque les
    JTI actifs (testé séparément), et même *sans* cette cascade le rotate
    refuserait au check ``user.enabled`` dans ``_resolve_refresh_subject_role``.
    On vérifie ici l'invariant côté caller : l'AuthError est levée."""
    from logs_analyzer.services.auth_service import (
        create_user,
        rotate_refresh_token,
        set_user_enabled,
    )

    # Pas d'env-admin pour ce test : on veut isoler le chemin DB-user.
    monkeypatch.setenv("ADMIN_EMAIL", "")
    monkeypatch.setenv("ADMIN_PASSWORD_ARGON2", "")
    get_settings.cache_clear()

    user = create_user(email="alice@example.com", password="hunter2hunter2", role="viewer")
    token = issue_refresh_token(sub=user.email, role=user.role)

    set_user_enabled(user.id, enabled=False)
    with pytest.raises(AuthError):
        rotate_refresh_token(current_token=token)


def test_rotate_rejects_deleted_user(
    auth_env: str, tmp_data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Idem pour un user supprimé : le refresh signé devient inerte."""
    from logs_analyzer.services.auth_service import (
        create_user,
        delete_user,
        rotate_refresh_token,
    )

    monkeypatch.setenv("ADMIN_EMAIL", "")
    monkeypatch.setenv("ADMIN_PASSWORD_ARGON2", "")
    get_settings.cache_clear()

    user = create_user(email="bob@example.com", password="hunter2hunter2", role="editor")
    token = issue_refresh_token(sub=user.email, role=user.role)
    delete_user(user.id)
    with pytest.raises(AuthError):
        rotate_refresh_token(current_token=token)


def test_rotate_does_not_promote_deleted_editor_to_env_admin(
    auth_env: str, tmp_data_dir: Path
) -> None:
    """Régression bug_003 (ultrareview) — privilege escalation par
    rotation quand un user DB partage ``ADMIN_EMAIL``.

    Scénario : un editor créé en DB avec l'email de l'env-admin
    (le pattern overlay est explicitement supporté, cf. ``admin_login``)
    obtient un refresh ``role=editor``. L'admin le supprime. Avant le fix,
    ``rotate_refresh_token`` voyait ``get_user_by_email`` retourner None,
    tombait sur le fallback env-admin, et émettait un nouveau pair avec
    ``role=admin`` — promotion silencieuse pendant toute la TTL refresh.
    Le gate ``claims.role == 'admin'`` dans le fallback bloque ça."""
    from logs_analyzer.services.auth_service import (
        create_user,
        delete_user,
        rotate_refresh_token,
    )

    # ``auth_env`` fixture configure ADMIN_EMAIL=admin@example.com.
    user = create_user(email="admin@example.com", password="overlaypass", role="editor")
    # Refresh émis légitimement quand l'user était editor.
    token = issue_refresh_token(sub=user.email, role="editor")

    # Admin supprime l'overlay DB. Le JTI reste actif dans
    # ``auth_refresh_tokens`` (pas de cascade — comportement actuel).
    delete_user(user.id)

    # Doit refuser : email matche env-admin MAIS le refresh d'origine
    # n'était pas role=admin → pas de promotion via fallback.
    with pytest.raises(AuthError):
        rotate_refresh_token(current_token=token)


def test_delete_user_cascades_refresh_revocation(auth_env: str, tmp_data_dir: Path) -> None:
    """Quand un user est supprimé, ses refresh tokens encore actifs sont
    immédiatement révoqués (pas juste laissés à expirer naturellement).
    Sans cascade, la table ``auth_refresh_tokens`` traînait des rows
    inertes — propre côté sécu mais sale côté ops."""
    from logs_analyzer.services.auth_service import (
        _is_refresh_jti_active,
        create_user,
        delete_user,
    )

    user = create_user(email="dave@example.com", password="hunter2hunter2", role="editor")
    t1 = issue_refresh_token(sub=user.email, role=user.role)
    t2 = issue_refresh_token(sub=user.email, role=user.role)
    jti1 = decode_token(t1, expected_kind="refresh").jti
    jti2 = decode_token(t2, expected_kind="refresh").jti
    assert jti1 and jti2
    assert _is_refresh_jti_active(jti1) is True
    assert _is_refresh_jti_active(jti2) is True

    delete_user(user.id)

    assert _is_refresh_jti_active(jti1) is False
    assert _is_refresh_jti_active(jti2) is False


def test_set_user_enabled_false_cascades_refresh_revocation(
    auth_env: str, tmp_data_dir: Path
) -> None:
    """Désactiver un user révoque ses sessions immédiatement. Le rotate
    aurait de toute façon refusé via la check ``user.enabled``, mais on
    libère la table sans attendre."""
    from logs_analyzer.services.auth_service import (
        _is_refresh_jti_active,
        create_user,
        set_user_enabled,
    )

    user = create_user(email="erin@example.com", password="hunter2hunter2", role="viewer")
    token = issue_refresh_token(sub=user.email, role=user.role)
    jti = decode_token(token, expected_kind="refresh").jti
    assert jti and _is_refresh_jti_active(jti) is True

    set_user_enabled(user.id, enabled=False)
    assert _is_refresh_jti_active(jti) is False

    # Re-enable ne ressuscite évidemment pas le token (révoqué = définitif).
    set_user_enabled(user.id, enabled=True)
    assert _is_refresh_jti_active(jti) is False


def test_update_user_password_cascades_refresh_revocation(
    auth_env: str, tmp_data_dir: Path
) -> None:
    """Changer le mot de passe doit invalider les sessions ouvertes —
    pattern "your password was changed, please log in again everywhere"."""
    from logs_analyzer.services.auth_service import (
        _is_refresh_jti_active,
        create_user,
        update_user_password,
    )

    user = create_user(email="frank@example.com", password="hunter2hunter2", role="viewer")
    token = issue_refresh_token(sub=user.email, role=user.role)
    jti = decode_token(token, expected_kind="refresh").jti
    assert jti and _is_refresh_jti_active(jti) is True

    update_user_password(user.id, password="newpass-newpass")
    assert _is_refresh_jti_active(jti) is False


def test_revoke_all_refresh_for_subject_is_case_insensitive(
    auth_env: str, tmp_data_dir: Path
) -> None:
    """L'email est normalisé en lower case partout (cf. ``create_user``,
    ``get_user_by_email``). La cascade doit suivre la même règle pour ne
    pas laisser des refresh actifs avec une casse différente."""
    from logs_analyzer.services.auth_service import (
        _is_refresh_jti_active,
        revoke_all_refresh_for_subject,
    )

    token = issue_refresh_token(sub="Mixed.Case@Example.Com", role="admin")
    jti = decode_token(token, expected_kind="refresh").jti
    assert jti
    revoked = revoke_all_refresh_for_subject("MIXED.CASE@example.com")
    assert revoked == 1
    assert _is_refresh_jti_active(jti) is False


def test_update_user_role_changes_db_and_validates(auth_env: str, tmp_data_dir: Path) -> None:
    from logs_analyzer.services.auth_service import (
        create_user,
        get_user_by_email,
        update_user_role,
    )

    user = create_user(email="grace@example.com", password="hunter2hunter2", role="viewer")
    updated = update_user_role(user.id, role="editor")
    assert updated is not None and updated.role == "editor"
    # Persisté en DB.
    assert get_user_by_email("grace@example.com").role == "editor"  # type: ignore[union-attr]
    # Rôle inconnu → ValueError.
    with pytest.raises(ValueError):
        update_user_role(user.id, role="superadmin")
    # User inexistant → None.
    assert update_user_role("00000000-0000-0000-0000-000000000000", role="admin") is None


def test_rotate_still_allows_env_admin_fallback_when_role_admin(
    auth_env: str, tmp_data_dir: Path
) -> None:
    """Le fallback env-admin reste fonctionnel pour le cas légitime :
    env-admin a été signé en bootstrap (jamais persisté en DB), il doit
    pouvoir rotater son refresh sans qu'on exige un row ``auth_users``."""
    from logs_analyzer.services.auth_service import rotate_refresh_token

    token = issue_refresh_token(sub="admin@example.com", role="admin")
    access, new_refresh, role = rotate_refresh_token(current_token=token)
    assert role == "admin"
    assert access and new_refresh and new_refresh != token


def test_rotate_uses_current_db_role_not_jwt_claim(auth_env: str, tmp_data_dir: Path) -> None:
    """Si l'admin a downgradé un user depuis l'émission du token, le
    nouveau access doit refléter le rôle DB courant — un attaquant ne peut
    pas re-imprimer "admin" simplement en faisant tourner son ancien JWT."""
    from logs_analyzer.services.auth_service import (
        create_user,
        rotate_refresh_token,
        update_user_role,
    )

    user = create_user(email="carol@example.com", password="hunter2hunter2", role="admin")
    # JWT émis quand l'user était admin.
    token = issue_refresh_token(sub=user.email, role="admin")
    update_user_role(user.id, role="viewer")

    new_access, _, role = rotate_refresh_token(current_token=token)
    assert role == "viewer"
    new_claims = decode_token(new_access, expected_kind="access")
    assert new_claims.role == "viewer"


def test_purge_expired_refresh_tokens_removes_only_expired(
    auth_env: str, tmp_data_dir: Path
) -> None:
    """Le cleanup periodique ne doit jamais toucher les rows non expirés."""
    from logs_analyzer.services.auth_service import (
        _is_refresh_jti_active,
        _meta_conn,
        _record_active_refresh_jti,
        purge_expired_refresh_tokens,
    )

    now = datetime.now(UTC)
    _record_active_refresh_jti(
        jti="expired-jti",
        subject="admin@x.com",
        issued_at=now - timedelta(days=10),
        expires_at=now - timedelta(days=3),
    )
    _record_active_refresh_jti(
        jti="active-jti",
        subject="admin@x.com",
        issued_at=now,
        expires_at=now + timedelta(days=7),
    )
    removed = purge_expired_refresh_tokens()
    assert removed == 1
    # Active reste lisible ; expired est parti.
    assert _is_refresh_jti_active("active-jti") is True
    with _meta_conn() as c:
        row = c.execute(
            "SELECT * FROM auth_refresh_tokens WHERE jti = ?", ("expired-jti",)
        ).fetchone()
    assert row is None
