"""T-B-49 — Service tenancy : projets, users, api keys.

Ce module gère le CRUD multi-tenant au-dessus de la base SQLite metadata
(migration ``migrations_meta/_0005_tenancy.py``). Les sessions deviennent
scopées à un projet ; à défaut, elles tombent sur le projet ``default``
créé par la migration.

API publique :
- :func:`get_default_project_id` — UUID du projet "default" (création
  paresseuse si la migration n'a pas encore tourné).
- :func:`create_project`, :func:`get_project`, :func:`list_projects`,
  :func:`update_project`, :func:`delete_project`.
- :func:`list_sessions_for_project`, :func:`count_sessions_for_project`.
- :func:`create_api_key`, :func:`verify_api_key`, :func:`list_api_keys`,
  :func:`delete_api_key`.
"""

from __future__ import annotations

import re
import secrets
import sqlite3
import uuid as uuidlib
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from logs_analyzer.migrations import apply_metadata_migrations
from logs_analyzer.migrations_meta import apply_meta_migrations
from logs_analyzer.sqlite_util import connect_metadata

DEFAULT_PROJECT_SLUG = "default"
DEFAULT_PROJECT_ID = "00000000-0000-0000-0000-000000000002"
SYSTEM_USER_ID = "00000000-0000-0000-0000-000000000001"

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


@dataclass
class Project:
    id: str
    slug: str
    name: str
    owner_id: str | None
    created_at: str
    updated_at: str


@dataclass
class ApiKeyRecord:
    id: str
    hashed_key_prefix: str
    project_id: str
    scopes: str
    expires_at: str | None
    created_at: str


@dataclass
class Membership:
    """Phase 4.3 étape 1 — lien user JWT (email) ↔ projet."""

    id: str
    user_email: str
    project_id: str
    role: str
    created_at: str


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def _conn():  # type: ignore[no-untyped-def]
    conn = connect_metadata()
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_tenancy() -> None:
    """Applique toutes les migrations metadata + meta (idempotent)."""
    with _conn() as c:
        apply_metadata_migrations(c)
        apply_meta_migrations(c)


def get_default_project_id() -> str:
    """Retourne l'UUID du projet "default", création paresseuse si manquant."""
    init_tenancy()
    with _conn() as c:
        row = c.execute(
            "SELECT id FROM projects WHERE slug = ?",
            (DEFAULT_PROJECT_SLUG,),
        ).fetchone()
        if row:
            return str(row["id"])
        # Création paresseuse en cas d'incohérence.
        now = _now()
        c.execute(
            "INSERT OR IGNORE INTO users (id, email, role, created_at, updated_at) "
            "VALUES (?, 'system@local', 'admin', ?, ?)",
            (SYSTEM_USER_ID, now, now),
        )
        c.execute(
            "INSERT OR IGNORE INTO projects (id, slug, name, owner_id, "
            "created_at, updated_at) VALUES (?, ?, 'Default project', ?, ?, ?)",
            (DEFAULT_PROJECT_ID, DEFAULT_PROJECT_SLUG, SYSTEM_USER_ID, now, now),
        )
    return DEFAULT_PROJECT_ID


def _slugify(value: str) -> str:
    s = value.strip().lower()
    s = re.sub(r"[^a-z0-9-]+", "-", s)
    s = re.sub(r"-+", "-", s).strip("-")
    return s or "project"


def _unique_slug(conn: sqlite3.Connection, base: str) -> str:
    if not _SLUG_RE.match(base):
        base = _slugify(base)
    candidate = base
    suffix = 2
    while conn.execute("SELECT 1 FROM projects WHERE slug = ?", (candidate,)).fetchone():
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate


def create_project(*, name: str, slug: str | None = None, owner_id: str | None = None) -> Project:
    init_tenancy()
    pid = str(uuidlib.uuid4())
    now = _now()
    with _conn() as c:
        final_slug = _unique_slug(c, slug or _slugify(name))
        c.execute(
            "INSERT INTO projects (id, slug, name, owner_id, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (pid, final_slug, name, owner_id, now, now),
        )
    return Project(
        id=pid, slug=final_slug, name=name, owner_id=owner_id, created_at=now, updated_at=now
    )


def get_project(project_ref: str) -> Project | None:
    """Retrouve un projet par UUID ou slug."""
    init_tenancy()
    with _conn() as c:
        row = c.execute(
            "SELECT * FROM projects WHERE id = ? OR slug = ?",
            (project_ref, project_ref),
        ).fetchone()
    return Project(**dict(row)) if row else None


def list_projects(*, limit: int = 50, offset: int = 0) -> list[Project]:
    init_tenancy()
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM projects ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    return [Project(**dict(r)) for r in rows]


def count_projects() -> int:
    init_tenancy()
    with _conn() as c:
        row = c.execute("SELECT COUNT(*) FROM projects").fetchone()
    return int(row[0]) if row else 0


def update_project(project_ref: str, **fields: Any) -> Project | None:
    if not fields:
        return get_project(project_ref)
    fields["updated_at"] = _now()
    cols = ", ".join(f"{k} = ?" for k in fields)
    init_tenancy()
    with _conn() as c:
        sql = f"UPDATE projects SET {cols} WHERE id = ? OR slug = ?"  # noqa: S608
        c.execute(sql, (*fields.values(), project_ref, project_ref))
    return get_project(project_ref)


def delete_project(project_ref: str) -> bool:
    """Supprime un projet. Refuse le projet ``default``.

    Les sessions liees deviennent orphelines (``project_id`` set NULL via
    la FK ON DELETE SET NULL). Le projet default reste un conteneur systeme
    stable pour la retrocompat single-user et le bootstrap auth.
    """
    init_tenancy()
    p = get_project(project_ref)
    if p is None:
        return False
    if p.slug == DEFAULT_PROJECT_SLUG or p.id == DEFAULT_PROJECT_ID:
        raise ValueError("cannot delete default project")
    with _conn() as c:
        c.execute("DELETE FROM projects WHERE id = ?", (p.id,))
    return True


# ---------------------------------------------------------------------------
# Sessions scopées au projet
# ---------------------------------------------------------------------------


def assign_session_project(session_id: str, project_id: str) -> None:
    init_tenancy()
    with _conn() as c:
        c.execute(
            "UPDATE sessions SET project_id = ? WHERE id = ?",
            (project_id, session_id),
        )


def list_sessions_for_project(
    project_ref: str,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:
    init_tenancy()
    p = get_project(project_ref)
    if p is None:
        return []
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM sessions WHERE project_id = ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (p.id, limit, offset),
        ).fetchall()
    return [dict(r) for r in rows]


def count_sessions_for_project(project_ref: str) -> int:
    init_tenancy()
    p = get_project(project_ref)
    if p is None:
        return 0
    with _conn() as c:
        row = c.execute(
            "SELECT COUNT(*) FROM sessions WHERE project_id = ?",
            (p.id,),
        ).fetchone()
    return int(row[0]) if row else 0


# ---------------------------------------------------------------------------
# Phase 4.3 étape 1 — memberships par projet (isolation des JWT)
# ---------------------------------------------------------------------------

_MEMBERSHIP_ROLES = ("viewer", "editor")


def upsert_membership(*, user_email: str, project_ref: str, role: str = "viewer") -> Membership:
    """Ajoute (ou met à jour le rôle d')un membership user↔projet."""
    if role not in _MEMBERSHIP_ROLES:
        raise ValueError(f"membership role must be one of {_MEMBERSHIP_ROLES}, got {role!r}")
    email = user_email.strip().lower()
    if not email or "@" not in email:
        raise ValueError(f"invalid user email: {user_email!r}")
    p = get_project(project_ref)
    if p is None:
        raise LookupError(f"project not found: {project_ref}")
    mid = str(uuidlib.uuid4())
    now = _now()
    with _conn() as c:
        c.execute(
            """
            INSERT INTO project_memberships (id, user_email, project_id, role, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (user_email, project_id) DO UPDATE SET role = excluded.role
            """,
            (mid, email, p.id, role, now),
        )
        row = c.execute(
            "SELECT * FROM project_memberships WHERE user_email = ? AND project_id = ?",
            (email, p.id),
        ).fetchone()
    assert row is not None
    return Membership(**dict(row))


def remove_membership(*, user_email: str, project_ref: str) -> bool:
    p = get_project(project_ref)
    if p is None:
        return False
    with _conn() as c:
        cur = c.execute(
            "DELETE FROM project_memberships WHERE user_email = ? AND project_id = ?",
            (user_email.strip().lower(), p.id),
        )
    return bool(cur.rowcount > 0)


def list_memberships(*, project_ref: str) -> list[Membership]:
    p = get_project(project_ref)
    if p is None:
        return []
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM project_memberships WHERE project_id = ? ORDER BY created_at ASC",
            (p.id,),
        ).fetchall()
    return [Membership(**dict(r)) for r in rows]


def project_roles_for_email(user_email: str) -> dict[str, str] | None:
    """Rôles par projet de l'utilisateur : ``{project_id: role}``.

    Retourne ``None`` si l'utilisateur n'a AUCUN membership — sémantique
    « non restreint » (comportement historique cross-tenant, compat MVP ;
    le mode ``TENANCY_STRICT`` transforme ce None en accès vide côté
    middleware). Un dict (même d'un seul élément) = accès restreint.
    """
    init_tenancy()
    with _conn() as c:
        rows = c.execute(
            "SELECT project_id, role FROM project_memberships WHERE user_email = ?",
            (user_email.strip().lower(),),
        ).fetchall()
    if not rows:
        return None
    return {str(r["project_id"]): str(r["role"]) for r in rows}


def project_ids_for_email(user_email: str) -> list[str] | None:
    """Compat : projets membres sans les rôles (cf. project_roles_for_email)."""
    roles = project_roles_for_email(user_email)
    return None if roles is None else list(roles)


def membership_to_dict(m: Membership) -> dict[str, Any]:
    return asdict(m)


# ---------------------------------------------------------------------------
# API keys (T-B-50)
# ---------------------------------------------------------------------------


def _hash_api_key(raw: str) -> str:
    """Hash via argon2 si disponible, fallback sha256 (tests sans argon2)."""
    try:
        from argon2 import PasswordHasher

        ph = PasswordHasher()
        return ph.hash(raw)
    except Exception:  # pragma: no cover - fallback déterministe
        import hashlib

        return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _verify_api_key_hash(raw: str, hashed: str) -> bool:
    if hashed.startswith("sha256:"):
        import hashlib

        return secrets.compare_digest(
            hashed[len("sha256:") :],
            hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        )
    try:
        from argon2 import PasswordHasher
        from argon2.exceptions import VerifyMismatchError

        try:
            return PasswordHasher().verify(hashed, raw)
        except VerifyMismatchError:
            return False
    except Exception:
        return False


def create_api_key(
    *,
    project_id: str,
    scopes: str = "",
    expires_at: str | None = None,
) -> tuple[ApiKeyRecord, str]:
    """Crée une API key : retourne (record, raw_key). raw_key non rejouable."""
    init_tenancy()
    raw_key = secrets.token_urlsafe(32)
    prefix = raw_key[:8]
    hashed = _hash_api_key(raw_key)
    kid = str(uuidlib.uuid4())
    now = _now()
    with _conn() as c:
        c.execute(
            "INSERT INTO api_keys (id, hashed_key_prefix, hashed_key, project_id, "
            "scopes, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (kid, prefix, hashed, project_id, scopes, expires_at, now),
        )
    rec = ApiKeyRecord(
        id=kid,
        hashed_key_prefix=prefix,
        project_id=project_id,
        scopes=scopes,
        expires_at=expires_at,
        created_at=now,
    )
    return rec, raw_key


def list_api_keys(project_ref: str) -> list[ApiKeyRecord]:
    init_tenancy()
    p = get_project(project_ref)
    if p is None:
        return []
    with _conn() as c:
        rows = c.execute(
            "SELECT id, hashed_key_prefix, project_id, scopes, expires_at, created_at "
            "FROM api_keys WHERE project_id = ? ORDER BY created_at DESC",
            (p.id,),
        ).fetchall()
    return [ApiKeyRecord(**dict(r)) for r in rows]


def get_api_key(api_key_id: str) -> ApiKeyRecord | None:
    init_tenancy()
    with _conn() as c:
        row = c.execute(
            "SELECT id, hashed_key_prefix, project_id, scopes, expires_at, created_at "
            "FROM api_keys WHERE id = ?",
            (api_key_id,),
        ).fetchone()
    return ApiKeyRecord(**dict(row)) if row else None


def delete_api_key(api_key_id: str) -> bool:
    init_tenancy()
    with _conn() as c:
        cur = c.execute("DELETE FROM api_keys WHERE id = ?", (api_key_id,))
    return bool(cur.rowcount > 0)


def verify_api_key(raw: str) -> ApiKeyRecord | None:
    """Vérifie une key brute : retourne le record si valide et non expirée."""
    if not raw:
        return None
    init_tenancy()
    prefix = raw[:8]
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM api_keys WHERE hashed_key_prefix = ?",
            (prefix,),
        ).fetchall()
    now = _now()
    for row in rows:
        d = dict(row)
        hashed = d.pop("hashed_key")
        if d.get("expires_at") and d["expires_at"] < now:
            continue
        if _verify_api_key_hash(raw, hashed):
            return ApiKeyRecord(**d)
    return None


def project_to_dict(p: Project) -> dict[str, Any]:
    return asdict(p)


def api_key_to_dict(k: ApiKeyRecord) -> dict[str, Any]:
    return asdict(k)
