"""T-B-50 — Endpoints ``/api/v1/auth/*``.

Couvre :

- ``POST /auth/login`` : email + password → access + refresh JWT
- ``POST /auth/refresh`` : refresh JWT → nouvelle paire (rotation)
- ``GET  /auth/me``    : identité du porteur d'un access JWT valide
- ``POST/GET/DELETE/PATCH /auth/users`` : gestion multi-users (admin-only)

Les endpoints d'auth renvoient ``503 Service Unavailable`` si l'auth n'est
pas configurée (ni admin env ni user en DB). Pas de 404 pour ne pas
confondre "endpoint absent" avec "endpoint désactivé".

Les mauvaises credentials renvoient ``401`` avec un message générique
(``invalid credentials``) — pas d'information sur quel champ a échoué.

Le throttling est délégué au middleware rate-limit existant (T-B-11) qui
limite déjà les writes à 30/min/IP — suffisant comme garde-fou anti
brute-force pour un single-admin.
"""

from __future__ import annotations

import sqlite3

import structlog
from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import JSONResponse

from logs_analyzer.schemas.auth import (
    CreateUserRequest,
    LoginRequest,
    MeResponse,
    RefreshRequest,
    RevokeSessionsResponse,
    SetEnabledRequest,
    TokenPair,
    UpdatePasswordRequest,
    UpdateRoleRequest,
    UserOut,
)
from logs_analyzer.services.auth_service import (
    AuthError,
    User,
    admin_login,
    create_user,
    decode_token,
    delete_user,
    is_admin_configured,
    list_users,
    revoke_all_refresh_for_subject,
    revoke_refresh_jti,
    rotate_refresh_token,
    set_user_enabled,
    update_user_password,
    update_user_role,
)

log = structlog.get_logger()

router = APIRouter(prefix="/auth", tags=["auth"])


def _service_unavailable() -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "detail": (
                "Auth is not configured. Set JWT_SECRET and either "
                "ADMIN_EMAIL + ADMIN_PASSWORD_ARGON2 (env-admin), or create a "
                "user via POST /auth/users."
            )
        },
    )


@router.post(
    "/login",
    response_model=TokenPair,
    summary="Échange email+password contre une paire access/refresh JWT.",
)
async def login(body: LoginRequest) -> TokenPair | JSONResponse:
    if not is_admin_configured():
        return _service_unavailable()
    try:
        result = admin_login(email=body.email, password=body.password)
    except AuthError as exc:
        # On log l'IP via le middleware (request_id binding) ; ici juste un
        # warning corrélable. Pas le contenu du password évidemment.
        log.warning("auth.login_failed", email=body.email[:64], reason=str(exc))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid credentials",
        ) from exc
    log.info("auth.login_ok", email=body.email[:64], role=result.role)
    return TokenPair(
        access_token=result.access_token,
        refresh_token=result.refresh_token,
        role=result.role,
    )


@router.post(
    "/refresh",
    response_model=TokenPair,
    summary=(
        "Rotation atomique du refresh JWT : révoque le token consommé et "
        "émet une paire access+refresh fraîche."
    ),
)
async def refresh(body: RefreshRequest) -> TokenPair | JSONResponse:
    """Rotate le refresh : le JTI consommé est marqué ``revoked_at`` en DB
    et un nouveau refresh (nouveau JTI) est émis. Une seconde tentative de
    refresh avec l'ancien token sera donc rejetée — détection basique du
    replay d'un token volé.
    """
    if not is_admin_configured():
        return _service_unavailable()
    try:
        access, new_refresh, role = rotate_refresh_token(current_token=body.refresh_token)
    except AuthError as exc:
        log.info("auth.refresh_rejected", reason=str(exc))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid refresh token",
        ) from exc
    return TokenPair(
        access_token=access,
        refresh_token=new_refresh,
        role=role,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary=(
        "Révoque côté serveur le refresh token fourni. Idempotent : un "
        "token déjà révoqué / inconnu renvoie aussi 204."
    ),
)
async def logout(body: RefreshRequest) -> None:
    """Déconnexion explicite. À la différence de ``/refresh``, on ne lève
    pas si le token est expiré, mal formé, ou déjà consommé — le but est
    juste de garantir que *si* il était encore actif, il ne l'est plus
    après cet appel. Le frontend purge son storage en parallèle.

    On ne demande pas d'Authorization Bearer ici : un user dont l'access
    est déjà expiré (cas typique pour appuyer sur "Logout" après une
    longue inactivité) doit quand même pouvoir invalider son refresh.
    """
    try:
        claims = decode_token(body.refresh_token, expected_kind="refresh")
    except AuthError as exc:
        # Token expiré / mal formé / déjà révoqué : rien à invalider. On
        # log à info (pas warning) — ce n'est pas anormal côté client.
        log.info("auth.logout_noop", reason=str(exc))
        return None
    assert claims.jti is not None
    revoked = revoke_refresh_jti(claims.jti)
    log.info("auth.logout", subject=claims.sub, jti=claims.jti, revoked=revoked)
    return None


@router.get(
    "/me",
    response_model=MeResponse,
    summary="Identité du porteur d'un access JWT valide.",
)
async def me(
    authorization: str | None = Header(default=None),
) -> MeResponse:
    """Lit le header ``Authorization: Bearer <jwt>`` directement, sans passer
    par le middleware — cet endpoint *doit* fonctionner même si le middleware
    accepte aussi des API keys, car le client a besoin de connaître l'identité
    JWT spécifiquement.
    """
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="missing bearer token",
        )
    token = authorization[7:].strip()
    try:
        claims = decode_token(token, expected_kind="access")
    except AuthError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc
    return MeResponse(email=claims.sub, role=claims.role)


# ---------------------------------------------------------------------------
# Users (admin-only). Note : ``require_admin`` réutilise le décodage JWT au
# lieu de s'appuyer sur le middleware — la dépendance est plus explicite et
# fonctionne même quand ``AUTH_REQUIRED=false`` (auth opt-in dev pour le
# reste de l'API mais quand même requise pour la gestion des users).
# ---------------------------------------------------------------------------


def _user_to_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        role=user.role,
        enabled=user.enabled,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def require_admin(authorization: str | None = Header(default=None)) -> str:
    """Dependency : extrait le subject du Bearer JWT et exige ``role=admin``.
    Retourne l'email de l'admin appelant (utile pour l'audit log)."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="missing bearer token",
        )
    token = authorization[7:].strip()
    try:
        claims = decode_token(token, expected_kind="access")
    except AuthError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc
    if claims.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="admin role required",
        )
    return claims.sub


@router.get(
    "/users",
    response_model=list[UserOut],
    summary="Liste tous les users (admin only).",
)
async def list_all_users(_admin: str = Depends(require_admin)) -> list[UserOut]:
    return [_user_to_out(u) for u in list_users()]


@router.post(
    "/users",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crée un user (admin only). Mot de passe haché Argon2id.",
)
async def create_new_user(body: CreateUserRequest, admin: str = Depends(require_admin)) -> UserOut:
    try:
        user = create_user(email=body.email, password=body.password, role=body.role)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    except sqlite3.IntegrityError as exc:
        # Email duplicate (UNIQUE constraint).
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="email already exists",
        ) from exc
    log.info("auth.user_created", admin=admin, new_user_email=user.email, role=user.role)
    return _user_to_out(user)


@router.delete(
    "/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Supprime un user (admin only).",
)
async def delete_existing_user(user_id: str, admin: str = Depends(require_admin)) -> None:
    if not delete_user(user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="user not found")
    log.info("auth.user_deleted", admin=admin, user_id=user_id)


@router.patch(
    "/users/{user_id}/password",
    response_model=UserOut,
    summary="Change le mot de passe d'un user (admin only).",
)
async def change_user_password(
    user_id: str,
    body: UpdatePasswordRequest,
    admin: str = Depends(require_admin),
) -> UserOut:
    if not update_user_password(user_id, password=body.password):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="user not found")
    log.info("auth.user_password_changed", admin=admin, user_id=user_id)
    users = [u for u in list_users() if u.id == user_id]
    if not users:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="user not found")
    return _user_to_out(users[0])


@router.patch(
    "/users/{user_id}/enabled",
    response_model=UserOut,
    summary="Active/désactive un user (admin only).",
)
async def set_enabled(
    user_id: str,
    body: SetEnabledRequest,
    admin: str = Depends(require_admin),
) -> UserOut:
    user = set_user_enabled(user_id, enabled=body.enabled)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="user not found")
    log.info("auth.user_enabled_changed", admin=admin, user_id=user_id, enabled=body.enabled)
    return _user_to_out(user)


@router.patch(
    "/users/{user_id}/role",
    response_model=UserOut,
    summary="Change le rôle d'un user (admin only).",
)
async def change_user_role(
    user_id: str,
    body: UpdateRoleRequest,
    admin: str = Depends(require_admin),
) -> UserOut:
    """Le nouveau rôle s'applique immédiatement aux nouveaux logins et au
    prochain ``/auth/refresh`` du user (qui revalide le rôle DB). Les
    access tokens déjà émis gardent leur rôle d'origine jusqu'à expiration
    (par défaut 60 min) — c'est volontaire pour éviter de casser une
    requête en vol."""
    try:
        user = update_user_role(user_id, role=body.role)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="user not found")
    log.info("auth.user_role_changed", admin=admin, user_id=user_id, role=body.role)
    return _user_to_out(user)


@router.post(
    "/users/{user_id}/revoke-sessions",
    response_model=RevokeSessionsResponse,
    summary=(
        "Révoque tous les refresh tokens actifs d'un user (admin only). "
        "Force-logout immédiat : le user devra re-login. Les access tokens "
        "déjà émis restent valides jusqu'à expiration."
    ),
)
async def revoke_user_sessions(
    user_id: str,
    admin: str = Depends(require_admin),
) -> RevokeSessionsResponse:
    """Idempotent : appeler sur un user sans session active renvoie
    ``revoked=0`` (et 200, pas 404 — on a fait notre job).

    Le user n'a *pas* besoin d'être disabled : on autorise un admin à
    couper les sessions sans verrouiller le compte (ex. suspicion de vol
    de refresh, on coupe et on laisse l'utilisateur re-login)."""
    users = [u for u in list_users() if u.id == user_id]
    if not users:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="user not found")
    target = users[0]
    revoked = revoke_all_refresh_for_subject(target.email)
    log.info(
        "auth.user_sessions_revoked",
        admin=admin,
        user_id=user_id,
        email=target.email[:64],
        revoked=revoked,
    )
    return RevokeSessionsResponse(revoked=revoked)
