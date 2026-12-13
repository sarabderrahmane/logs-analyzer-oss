"""Phase 4.1 (audit P1) — matrice route → garde RBAC, deny-by-default.

L'audit relève que le modèle d'autorisation est distribué (dépendances
``require_role``/``require_admin``, helpers de scope appelés dans les
handlers) et donc propice aux oublis. Ce test rend l'oubli impossible :

- Toute route **mutante** (POST/PUT/PATCH/DELETE) doit soit porter une
  garde déclarative détectable (``require_role`` / ``require_admin``),
  soit figurer dans :data:`HANDLER_GUARDED` avec la justification du
  mécanisme in-handler qui la protège, soit être un endpoint public
  assumé (:data:`PUBLIC_MUTATING`).
- Une nouvelle route mutante sans garde fait échouer ce test → l'auteur
  doit choisir consciemment son mécanisme et le déclarer.
- Une entrée de matrice devenue orpheline (route supprimée/renommée)
  fait aussi échouer → la matrice ne peut pas pourrir.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.routing import APIRoute

MUTATING = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# Endpoints mutants volontairement accessibles sans principal : le flux
# d'authentification lui-même.
PUBLIC_MUTATING: frozenset[tuple[str, str]] = frozenset(
    {
        ("POST", "/auth/login"),
        ("POST", "/auth/refresh"),
        ("POST", "/auth/logout"),
    }
)

# Routes protégées PAR LE HANDLER et non par une dépendance déclarative.
# Phase 4.1 : la matrice est VIDE — toutes les routes mutantes portent une
# garde déclarative (require_role / require_scope / require_global_admin /
# require_admin). NE PAS ajouter ici par confort : ce dict n'existe que pour
# absorber un cas exceptionnel documenté, pas pour contourner la règle.
HANDLER_GUARDED: dict[tuple[str, str], str] = {}

# Les dépendances déclaratives reconnues comme gardes valides.
_GUARD_QUALNAME_PREFIXES = ("require_role.", "require_scope.")
_GUARD_NAMES = ("require_admin", "require_global_admin")


def _normalize(path: str) -> str:
    """Replie le double montage /api + /api/v1 sur un chemin canonique."""
    for prefix in ("/api/v1", "/api"):
        if path.startswith(prefix):
            return path[len(prefix) :]
    return path


def _has_declared_guard(route: APIRoute) -> bool:
    def walk(dep: Any) -> bool:
        for sub in dep.dependencies:
            call = getattr(sub, "call", None)
            qual = getattr(call, "__qualname__", "")
            name = getattr(call, "__name__", "")
            if qual.startswith(_GUARD_QUALNAME_PREFIXES) or name in _GUARD_NAMES:
                return True
            if walk(sub):
                return True
        return False

    return walk(route.dependant)


@pytest.fixture()
def mutating_routes(tmp_data_dir) -> list[tuple[str, str, bool]]:  # type: ignore[no-untyped-def]
    """(method, normalized_path, has_declared_guard) pour chaque route mutante."""
    from logs_analyzer.main import create_app

    app = create_app()
    out: list[tuple[str, str, bool]] = []
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        for method in (route.methods or set()) & MUTATING:
            out.append((method, _normalize(route.path), _has_declared_guard(route)))
    return out


def test_every_mutating_route_has_a_declared_guard(mutating_routes) -> None:  # type: ignore[no-untyped-def]
    violations = []
    for method, path, guarded in mutating_routes:
        if guarded:
            continue
        if (method, path) in PUBLIC_MUTATING:
            continue
        if (method, path) in HANDLER_GUARDED:
            continue
        violations.append(f"{method} {path}")
    assert not violations, (
        "Routes mutantes sans garde RBAC déclarée :\n  "
        + "\n  ".join(sorted(set(violations)))
        + "\nAjouter `dependencies=[Depends(require_role(...))]` sur la route, "
        "ou (à défaut, mécanisme in-handler) la déclarer dans HANDLER_GUARDED "
        "de ce test avec sa justification."
    )


def test_handler_guarded_matrix_has_no_stale_entries(mutating_routes) -> None:  # type: ignore[no-untyped-def]
    known = {(m, p) for m, p, _ in mutating_routes}
    stale = [f"{m} {p}" for (m, p) in HANDLER_GUARDED if (m, p) not in known]
    assert not stale, (
        "Entrées HANDLER_GUARDED orphelines (route supprimée/renommée) :\n  "
        + "\n  ".join(sorted(stale))
    )


def test_dependency_guarded_routes_do_not_need_matrix_entries(mutating_routes) -> None:  # type: ignore[no-untyped-def]
    """Une route qui a gagné une garde déclarative doit sortir de la matrice
    (sinon la matrice masquerait une future régression)."""
    guarded = {(m, p) for m, p, g in mutating_routes if g}
    redundant = [f"{m} {p}" for (m, p) in HANDLER_GUARDED if (m, p) in guarded]
    assert not redundant, (
        "Entrées HANDLER_GUARDED redondantes (la route a une garde déclarative) :\n  "
        + "\n  ".join(sorted(redundant))
    )
