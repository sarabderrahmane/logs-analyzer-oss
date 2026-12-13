"""T-B-50 — Service auth JWT + multi-users.

Couvre désormais :

- Hash + verify de mot de passe (Argon2id via ``argon2-cffi``).
- Émission + décodage de JWT HS256 (PyJWT), avec rotation des refresh tokens
  via ``auth_refresh_tokens`` (CAS sur ``revoked_at IS NULL``).
- Multi-users en DB (table ``auth_users``) avec rôles ``admin``/``editor``/
  ``viewer``, CRUD admin-only exposé via ``api/auth.py``.
- ``admin_login`` : DB users d'abord (source of truth), fallback env-admin
  uniquement si l'email n'existe pas en DB (anti lock-out).

``require_role`` est désormais câblé sur l'ensemble des routes d'écriture
(``DELETE session`` = admin-only, le reste = editor+admin). Le mapping
role → scopes pour les JWT est dans ``middleware/auth.py::_ROLE_SCOPES`` ;
``api/_rbac.py::_ROLE_TO_SCOPES`` fait le pont inverse pour que les project
API keys (qui n'ont pas de rôle) restent acceptées via leurs scopes.
"""

from __future__ import annotations

import sqlite3
import sys
import uuid as uuidlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import jwt
import structlog
from argon2 import PasswordHasher
from argon2.exceptions import (
    InvalidHashError,
    VerificationError,
    VerifyMismatchError,
)

from logs_analyzer.config import get_settings
from logs_analyzer.sqlite_util import connect_metadata

log = structlog.get_logger()

# Single hasher partagé — paramètres par défaut Argon2id (memory_cost=64MB,
# time_cost=3, parallelism=4). Calibré pour ~50ms par hash sur un laptop
# moderne — suffisant pour ralentir une attaque brute-force sans bloquer
# trop longtemps un login légitime.
_hasher = PasswordHasher()


TokenKind = Literal["access", "refresh"]


@dataclass(frozen=True)
class TokenClaims:
    """Représentation typée des claims d'un JWT décodé. ``sub`` est l'email
    pour le MVP single-admin ; deviendra un user-id quand on aura une table
    users.

    ``jti`` n'est posé que pour les refresh tokens — c'est l'identifiant
    qu'on tracke en DB pour la rotation. Pour les access tokens, il vaut
    ``None`` (un access est stateless et expire vite, pas besoin de tracking).
    """

    sub: str
    role: str
    kind: TokenKind
    exp: int  # epoch seconds
    iat: int
    jti: str | None = None

    @property
    def is_access(self) -> bool:
        return self.kind == "access"

    @property
    def is_refresh(self) -> bool:
        return self.kind == "refresh"


class AuthError(Exception):
    """Levée pour tout échec de vérification (mauvais mot de passe, token
    invalide, expiré, etc). Le caller catche et map sur le status HTTP."""


# ---------------------------------------------------------------------------
# Password hashing
# ---------------------------------------------------------------------------


def hash_password(plain: str) -> str:
    """Hash Argon2id d'un mot de passe en clair. Retourne une chaîne
    ``$argon2id$...`` auto-décodable par ``verify_password``."""
    if not plain:
        raise ValueError("password must not be empty")
    return _hasher.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Compare ``plain`` au hash stocké. Retourne ``False`` plutôt que de
    lever pour les cas attendus (mismatch, hash mal formé, hash truncé).
    ``argon2-cffi`` peut lever ``VerificationError`` (parent) directement
    plutôt que ses sous-classes typées dans certains cas (hash dont la
    forme passe le pré-check Python mais que le binding C rejette au
    decoding) — on catche large pour être robuste."""
    if not plain or not hashed:
        return False
    try:
        return _hasher.verify(hashed, plain)
    except VerifyMismatchError:
        return False
    except InvalidHashError:
        log.warning("auth.invalid_hash_in_config")
        return False
    except VerificationError:
        # Hash structurellement parseable mais décodage C échoué (ex. hash
        # tronqué). Pas d'auth possible ; on log et on rejette.
        log.warning("auth.verification_error")
        return False


# Hash bidon utilisé pour rendre le ``verify_password`` timing-constant quand
# l'email n'existe pas en DB. Calculé une fois au module load. Garantit que
# le call argon2.verify est *fait*, pour ne pas leak l'absence du compte via
# un timing < 50ms (vs ~50ms quand on vérifie un vrai hash).
_TIMING_DUMMY_HASH = _hasher.hash("timing-dummy-never-matches-anything")


# ---------------------------------------------------------------------------
# JWT issuance / verification
# ---------------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(UTC)


def _build_claims(
    *, sub: str, role: str, kind: TokenKind, ttl: timedelta, jti: str | None = None
) -> dict[str, Any]:
    settings = get_settings()
    now = _now()
    payload: dict[str, Any] = {
        "sub": sub,
        "role": role,
        "kind": kind,
        "iat": int(now.timestamp()),
        "exp": int((now + ttl).timestamp()),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
    }
    if jti is not None:
        payload["jti"] = jti
    return payload


def _require_secret() -> str:
    secret = get_settings().jwt_secret
    if not secret:
        raise AuthError("jwt_secret is not configured")
    return secret


def issue_access_token(*, sub: str, role: str) -> str:
    """Émet un access token JWT HS256. Court (60 min par défaut)."""
    settings = get_settings()
    claims = _build_claims(
        sub=sub,
        role=role,
        kind="access",
        ttl=timedelta(minutes=settings.jwt_access_token_ttl_minutes),
    )
    return jwt.encode(claims, _require_secret(), algorithm="HS256")


def issue_refresh_token(*, sub: str, role: str) -> str:
    """Émet un refresh token JWT HS256 et l'enregistre comme actif en DB.

    Le JTI (UUIDv4) est embarqué dans les claims et inséré dans
    ``auth_refresh_tokens``. Sur la rotation suivante, on vérifie que ce
    JTI est toujours actif (présent + non révoqué) avant d'accepter le
    refresh ; on le révoque puis on émet un nouveau JTI.
    """
    settings = get_settings()
    jti = str(uuidlib.uuid4())
    ttl = timedelta(days=settings.jwt_refresh_token_ttl_days)
    claims = _build_claims(sub=sub, role=role, kind="refresh", ttl=ttl, jti=jti)
    token = jwt.encode(claims, _require_secret(), algorithm="HS256")
    _record_active_refresh_jti(
        jti=jti,
        subject=sub,
        issued_at=datetime.fromtimestamp(claims["iat"], tz=UTC),
        expires_at=datetime.fromtimestamp(claims["exp"], tz=UTC),
    )
    return token


def decode_token(token: str, *, expected_kind: TokenKind | None = None) -> TokenClaims:
    """Vérifie signature + iss/aud + expiration. Lève ``AuthError`` sur tout
    échec (incluant ``expected_kind`` mismatch — important pour ne pas
    accepter un refresh sur une route qui attend un access)."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            _require_secret(),
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("token expired") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthError(f"invalid token: {exc!s}") from exc

    kind = payload.get("kind")
    if kind not in ("access", "refresh"):
        raise AuthError(f"invalid token kind: {kind!r}")
    if expected_kind is not None and kind != expected_kind:
        raise AuthError(f"expected {expected_kind} token, got {kind}")

    sub = payload.get("sub")
    role = payload.get("role")
    if not isinstance(sub, str) or not sub:
        raise AuthError("missing or invalid sub claim")
    if not isinstance(role, str) or not role:
        raise AuthError("missing or invalid role claim")

    jti_raw = payload.get("jti")
    jti = jti_raw if isinstance(jti_raw, str) and jti_raw else None

    # Pour un refresh : on vérifie en plus que le JTI est toujours actif
    # (insertion par ``issue_refresh_token`` + non révoqué par une rotation
    # précédente). Empêche le replay d'un refresh déjà consommé.
    if kind == "refresh":
        if jti is None:
            raise AuthError("refresh token missing jti claim")
        if not _is_refresh_jti_active(jti):
            raise AuthError("refresh token revoked or unknown")

    return TokenClaims(
        sub=sub,
        role=role,
        kind=kind,
        exp=int(payload["exp"]),
        iat=int(payload["iat"]),
        jti=jti,
    )


# ---------------------------------------------------------------------------
# Refresh token tracking (DB) — T-B-50 rotation
# ---------------------------------------------------------------------------


def _ensure_refresh_token_schema() -> None:
    """Idempotent : applique la migration 0014 (table auth_refresh_tokens)
    avant chaque opération. Le service auth peut être appelé dans des
    contextes où ``apply_meta_migrations`` n'a pas encore tourné (tests,
    eager Celery tasks) — on assure soi-même."""
    from logs_analyzer import metadata as _metadata
    from logs_analyzer.migrations_meta import apply_meta_migrations

    _metadata.init_db()
    conn = connect_metadata()
    try:
        apply_meta_migrations(conn)
    finally:
        conn.close()


@contextmanager
def _meta_conn() -> Iterator[sqlite3.Connection]:
    _ensure_refresh_token_schema()
    conn = connect_metadata()
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _record_active_refresh_jti(
    *, jti: str, subject: str, issued_at: datetime, expires_at: datetime
) -> None:
    with _meta_conn() as c:
        c.execute(
            "INSERT INTO auth_refresh_tokens (jti, subject, issued_at, expires_at) "
            "VALUES (?, ?, ?, ?)",
            (jti, subject, _iso(issued_at), _iso(expires_at)),
        )


def _is_refresh_jti_active(jti: str) -> bool:
    """Un JTI est actif s'il existe en DB ET n'a pas été révoqué. On ne
    vérifie pas l'expiration ici — ``jwt.decode`` l'a déjà fait via le
    claim ``exp``. Cette table sert *exclusivement* à la révocation."""
    with _meta_conn() as c:
        row = c.execute(
            "SELECT revoked_at FROM auth_refresh_tokens WHERE jti = ?", (jti,)
        ).fetchone()
    if row is None:
        return False
    return row["revoked_at"] is None


def revoke_refresh_jti(jti: str) -> bool:
    """Marque un JTI comme révoqué. Retourne True si un row existait et a
    été modifié, False si le JTI n'existe pas ou était déjà révoqué.
    Compare-and-swap : ne révoque qu'un JTI actif, pour qu'un second appel
    concurrent (rotation race) signale qu'il a perdu la course."""
    with _meta_conn() as c:
        cur = c.execute(
            "UPDATE auth_refresh_tokens SET revoked_at = ? WHERE jti = ? AND revoked_at IS NULL",
            (_iso(_now()), jti),
        )
        return cur.rowcount > 0


def revoke_all_refresh_for_subject(subject: str) -> int:
    """Révoque *tous* les refresh tokens actifs d'un sujet (case-insensitive
    sur l'email). Retourne le nombre de JTI nouvellement révoqués.

    Utilisé par :
    - ``delete_user`` / ``set_user_enabled(False)`` pour s'assurer qu'un
      compte désactivé/supprimé ne traîne plus aucun refresh actif (sinon
      le JTI reste en DB jusqu'à expiration, juste inerte parce que
      ``rotate_refresh_token`` revalide le user, mais c'est de la dette).
    - L'endpoint admin de force-logout (``POST /auth/users/{id}/revoke-
      sessions``).
    - La détection de réutilisation (``rotate_refresh_token`` en cas de
      replay d'un JTI déjà consommé : on coupe tout l'arbre).
    """
    normalized = subject.strip().lower()
    with _meta_conn() as c:
        cur = c.execute(
            "UPDATE auth_refresh_tokens SET revoked_at = ? "
            "WHERE LOWER(subject) = ? AND revoked_at IS NULL",
            (_iso(_now()), normalized),
        )
        return cur.rowcount


def purge_expired_refresh_tokens() -> int:
    """Cleanup à appeler périodiquement (cron Celery beat). Supprime les
    rows dont ``expires_at`` est dans le passé — le JWT lui-même serait de
    toute façon refusé par ``jwt.decode`` via le claim ``exp``, on garde
    juste la table compacte."""
    cutoff = _iso(_now())
    with _meta_conn() as c:
        cur = c.execute("DELETE FROM auth_refresh_tokens WHERE expires_at < ?", (cutoff,))
        return cur.rowcount


def rotate_refresh_token(*, current_token: str) -> tuple[str, str, str]:
    """Vérifie le refresh JWT fourni, le révoque, et émet une paire
    (access, refresh, role) fraîche.

    Lève ``AuthError`` si le token est invalide, expiré, déjà révoqué, si
    une rotation concurrente a déjà gagné la course (CAS sur ``revoked_at``),
    ou si l'état courant du user en DB interdit la ré-authentification
    (user supprimé, disabled). Le rôle émis est celui de la DB (source of
    truth) — un downgrade de rôle est donc effectif au prochain refresh.
    """
    claims = decode_token(current_token, expected_kind="refresh")
    assert claims.jti is not None  # garanti par decode_token pour refresh

    # Re-check de l'état du sujet AVANT de consommer le JTI. ``sub`` est
    # l'email (cf. ``admin_login``) — on autorise le fallback env-admin si
    # le compte n'est pas en DB mais matche ``ADMIN_EMAIL``. On passe le
    # rôle d'origine pour interdire toute promotion via le chemin fallback :
    # un editor dont l'email a été supprimé ne doit pas remonter "admin"
    # juste parce qu'il matche ``ADMIN_EMAIL`` (cf. _resolve_… docstring).
    effective_role = _resolve_refresh_subject_role(claims.sub, claims.role)
    if effective_role is None:
        log.info("auth.refresh_rejected_subject", subject=claims.sub, jti=claims.jti)
        raise AuthError("subject is not allowed to refresh")

    if not revoke_refresh_jti(claims.jti):
        # Race : un autre /refresh concurrent a déjà consommé ce JTI.
        # On log et on refuse cette tentative.
        #
        # NOTE OAuth reuse-detection : le pattern "si un JTI déjà consommé
        # revient → cascade-revoke tout l'arbre du sujet" nécessite de
        # distinguer "ce JTI a été rotaté" (replay malveillant) de "ce JTI
        # a été révoqué par logout/disable" (legit). Aujourd'hui les deux
        # passent par ``revoked_at`` indifféremment, et ``decode_token``
        # rejette tout JTI non-actif AVANT qu'on n'arrive ici — donc le
        # cas "replay-of-rotated" n'atteint jamais cette branche. La vraie
        # reuse-detection demande une colonne séparée (``consumed_at``) et
        # un check d'état dans ``decode_token``. Reporté à plus tard.
        log.warning("auth.refresh_replay_attempt", subject=claims.sub, jti=claims.jti)
        raise AuthError("refresh token already consumed")
    new_access = issue_access_token(sub=claims.sub, role=effective_role)
    new_refresh = issue_refresh_token(sub=claims.sub, role=effective_role)
    return new_access, new_refresh, effective_role


def _resolve_refresh_subject_role(subject: str, claimed_role: str) -> str | None:
    """Retourne le rôle courant du sujet pour la rotation, ou ``None`` si le
    refresh doit être refusé (user supprimé ou disabled, et pas de fallback
    env-admin légitime).

    Sécurité importante : le fallback env-admin n'est honoré QUE si le
    refresh d'origine portait déjà ``role=admin``. Sinon un user DB en
    rôle ``editor`` qui se ferait supprimer alors que son email matche
    ``ADMIN_EMAIL`` verrait son rôle promu silencieusement à ``admin`` à
    la prochaine rotation (suppression DB → branche fallback env qui
    ignorait ``claims.role``). On garde la garantie que le fallback ne
    sert qu'au cas légitime "env-admin signé en bootstrap, jamais
    persisté en DB" — exactement ce que ``admin_login`` autorise sous
    re-vérification du password."""
    user = get_user_by_email(subject)
    if user is not None:
        return user.role if user.enabled else None
    # Pas en DB → autorise uniquement le fallback env-admin déjà connu de
    # ``admin_login`` (sinon un sub arbitraire signé par un secret leaké
    # pourrait se refresh indéfiniment).
    settings = get_settings()
    if not settings.admin_email or not settings.admin_password_argon2:
        return None
    if subject.strip().lower() != settings.admin_email.strip().lower():
        return None
    # Gate critique anti-escalation : voir docstring.
    if claimed_role != "admin":
        return None
    return "admin"


# ---------------------------------------------------------------------------
# Users (multi-user — table auth_users)
# ---------------------------------------------------------------------------


ALLOWED_ROLES: frozenset[str] = frozenset({"admin", "editor", "viewer"})


@dataclass(frozen=True)
class User:
    id: str
    email: str
    role: str
    enabled: bool
    created_at: str
    updated_at: str


def _row_to_user(row: sqlite3.Row) -> User:
    return User(
        id=row["id"],
        email=row["email"],
        role=row["role"],
        enabled=bool(row["enabled"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _validate_role(role: str) -> None:
    if role not in ALLOWED_ROLES:
        raise ValueError(f"role must be one of {sorted(ALLOWED_ROLES)}, got {role!r}")


def create_user(*, email: str, password: str, role: str = "viewer") -> User:
    """Crée un user (admin-only côté API). Lève ``ValueError`` sur rôle
    invalide ou ``sqlite3.IntegrityError`` sur email dupliqué."""
    _validate_role(role)
    if not email or not password:
        raise ValueError("email and password are required")
    uid = str(uuidlib.uuid4())
    now = _iso(_now())
    hashed = hash_password(password)
    normalized = email.strip().lower()
    with _meta_conn() as c:
        c.execute(
            "INSERT INTO auth_users (id, email, password_argon2, role, enabled, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, 1, ?, ?)",
            (uid, normalized, hashed, role, now, now),
        )
        row = c.execute("SELECT * FROM auth_users WHERE id = ?", (uid,)).fetchone()
    assert row is not None
    return _row_to_user(row)


def list_users() -> list[User]:
    with _meta_conn() as c:
        rows = c.execute("SELECT * FROM auth_users ORDER BY created_at ASC").fetchall()
    return [_row_to_user(r) for r in rows]


def get_user_by_email(email: str) -> User | None:
    normalized = email.strip().lower()
    with _meta_conn() as c:
        row = c.execute("SELECT * FROM auth_users WHERE email = ?", (normalized,)).fetchone()
    return _row_to_user(row) if row else None


def delete_user(user_id: str) -> bool:
    """Supprime un user. Cascade : tous ses refresh tokens encore actifs
    sont aussi révoqués — sinon ils restent en DB jusqu'à expiration et
    polluent le tracking ``auth_refresh_tokens`` sans valeur (le rotate
    les rejetterait de toute façon via ``_resolve_refresh_subject_role``)."""
    with _meta_conn() as c:
        row = c.execute("SELECT email FROM auth_users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            return False
        email = row["email"]
        c.execute("DELETE FROM auth_users WHERE id = ?", (user_id,))
    revoked = revoke_all_refresh_for_subject(email)
    if revoked:
        log.info("auth.user_deleted_with_refresh_cascade", email=email[:64], revoked=revoked)
    return True


def set_user_enabled(user_id: str, *, enabled: bool) -> User | None:
    """Soft-enable/disable. Un user disabled ne peut plus login *ni se
    refresh* — ``rotate_refresh_token`` revalide l'état DB du sujet avant
    d'émettre une nouvelle paire. Quand on passe en ``enabled=False`` on
    révoque aussi tous ses refresh tokens encore actifs : le défense en
    profondeur est gratuite ici (un row de plus à updater), et ça libère
    immédiatement la table sans attendre l'expiration."""
    with _meta_conn() as c:
        cur = c.execute(
            "UPDATE auth_users SET enabled = ?, updated_at = ? WHERE id = ?",
            (int(bool(enabled)), _iso(_now()), user_id),
        )
        if cur.rowcount == 0:
            return None
        row = c.execute("SELECT * FROM auth_users WHERE id = ?", (user_id,)).fetchone()
    assert row is not None
    user = _row_to_user(row)
    if not enabled:
        revoked = revoke_all_refresh_for_subject(user.email)
        if revoked:
            log.info(
                "auth.user_disabled_with_refresh_cascade",
                email=user.email[:64],
                revoked=revoked,
            )
    return user


def update_user_password(user_id: str, *, password: str) -> bool:
    """Change le password d'un user. Cascade : on révoque aussi ses
    refresh tokens — un changement de password doit invalider toutes les
    sessions ouvertes (pattern classique "your password was changed,
    please login again everywhere")."""
    if not password:
        raise ValueError("password must not be empty")
    hashed = hash_password(password)
    with _meta_conn() as c:
        cur = c.execute(
            "UPDATE auth_users SET password_argon2 = ?, updated_at = ? WHERE id = ?",
            (hashed, _iso(_now()), user_id),
        )
        if cur.rowcount == 0:
            return False
        row = c.execute("SELECT email FROM auth_users WHERE id = ?", (user_id,)).fetchone()
    if row is not None:
        revoked = revoke_all_refresh_for_subject(row["email"])
        if revoked:
            log.info(
                "auth.user_password_changed_with_refresh_cascade",
                email=row["email"][:64],
                revoked=revoked,
            )
    return True


def update_user_role(user_id: str, *, role: str) -> User | None:
    """Change le rôle d'un user (admin-only via API). Lève ``ValueError``
    sur rôle inconnu. Retourne ``None`` si l'user n'existe pas, sinon
    l'user à jour.

    Pas de cascade refresh : un changement de rôle ne casse pas la session
    ouverte ; ``rotate_refresh_token`` lit ``user.role`` à chaque rotation
    et appliquera le nouveau rôle au prochain refresh (TTL access par
    défaut 60 min)."""
    _validate_role(role)
    with _meta_conn() as c:
        cur = c.execute(
            "UPDATE auth_users SET role = ?, updated_at = ? WHERE id = ?",
            (role, _iso(_now()), user_id),
        )
        if cur.rowcount == 0:
            return None
        row = c.execute("SELECT * FROM auth_users WHERE id = ?", (user_id,)).fetchone()
    assert row is not None
    return _row_to_user(row)


def _verify_user_credentials(email: str, password: str) -> User | None:
    """Lookup DB + verify password. Retourne le ``User`` si OK, ``None``
    sinon (user inexistant, disabled, mauvais password). Timing-safe : on
    vérifie *toujours* un hash, même si l'email n'existe pas, pour ne pas
    fuiter l'existence du compte.
    """
    user = get_user_by_email(email)
    if user is None:
        # Hash bidon pour ne pas court-circuiter le verify et fuiter le
        # timing "ce compte n'existe pas".
        verify_password(password, _TIMING_DUMMY_HASH)
        return None
    if not user.enabled:
        verify_password(password, _TIMING_DUMMY_HASH)
        return None
    with _meta_conn() as c:
        row = c.execute(
            "SELECT password_argon2 FROM auth_users WHERE id = ?", (user.id,)
        ).fetchone()
    if row is None:
        return None
    if not verify_password(password, row["password_argon2"]):
        return None
    return user


# ---------------------------------------------------------------------------
# Login (DB users first, env-admin fallback for lock-out protection)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LoginResult:
    access_token: str
    refresh_token: str
    role: str


def admin_login(*, email: str, password: str) -> LoginResult:
    """Authentifie un user et émet une paire access/refresh.

    Résolution :

    1. Lookup en table ``auth_users`` (case-insensitive). Si trouvé et
       enabled, vérifie le password — succès ou ``AuthError`` (peu importe
       que l'env admin matche par ailleurs).
    2. Sinon (pas en DB), fallback sur ``ADMIN_EMAIL`` + ``ADMIN_PASSWORD_
       ARGON2`` de l'env. Garde le bootstrap fonctionnel + protège du
       lock-out si on supprime l'admin en DB par erreur.
    3. Sinon → ``AuthError("invalid credentials")``.

    Le rôle émis dans le JWT est celui de la table DB ; pour le fallback
    env-admin, c'est toujours ``"admin"``.

    Timing-safe : on garantit un appel ``verify_password`` même quand le
    compte n'existe pas, pour empêcher un oracle de timing trivial sur
    l'existence d'un email.
    """
    if not get_settings().jwt_secret:
        raise AuthError("admin auth is not configured")

    normalized = email.strip().lower()

    db_user = get_user_by_email(normalized)
    if db_user is not None:
        verified = _verify_user_credentials(normalized, password)
        if verified is None:
            raise AuthError("invalid credentials")
        return LoginResult(
            access_token=issue_access_token(sub=verified.email, role=verified.role),
            refresh_token=issue_refresh_token(sub=verified.email, role=verified.role),
            role=verified.role,
        )

    # Pas en DB → fallback env.
    settings = get_settings()
    if not settings.admin_email or not settings.admin_password_argon2:
        # Timing : on hash quand même pour rester constant-time avec le
        # chemin "DB user inexistant + env admin configuré".
        verify_password(password, _TIMING_DUMMY_HASH)
        raise AuthError("invalid credentials")

    expected = settings.admin_email.strip().lower()
    email_ok = normalized == expected
    password_ok = verify_password(password, settings.admin_password_argon2)
    if not (email_ok and password_ok):
        raise AuthError("invalid credentials")

    return LoginResult(
        access_token=issue_access_token(sub=expected, role="admin"),
        refresh_token=issue_refresh_token(sub=expected, role="admin"),
        role="admin",
    )


def is_admin_configured() -> bool:
    """L'auth est utilisable si un JWT secret est posé ET (un admin env OU
    au moins un user en DB)."""
    settings = get_settings()
    if not settings.jwt_secret:
        return False
    if settings.admin_email and settings.admin_password_argon2:
        return True
    try:
        return any(u.enabled for u in list_users())
    except sqlite3.Error:
        return False


# ---------------------------------------------------------------------------
# CLI : générer un hash Argon2 pour seed un admin
# ---------------------------------------------------------------------------


def _cli_hash_password(password: str) -> None:
    print(hash_password(password))  # noqa: T201 — CLI output


def _main() -> int:
    """Petite CLI : ``python -m logs_analyzer.services.auth_service hash <pwd>``
    imprime le hash Argon2 à coller dans ``ADMIN_PASSWORD_ARGON2``."""
    if len(sys.argv) < 2:
        print("usage: python -m logs_analyzer.services.auth_service hash <password>")  # noqa: T201
        return 2
    cmd = sys.argv[1]
    if cmd == "hash":
        if len(sys.argv) < 3:
            print("usage: ... hash <password>", file=sys.stderr)  # noqa: T201
            return 2
        _cli_hash_password(sys.argv[2])
        return 0
    print(f"unknown command: {cmd!r}", file=sys.stderr)  # noqa: T201
    return 2


if __name__ == "__main__":
    sys.exit(_main())
