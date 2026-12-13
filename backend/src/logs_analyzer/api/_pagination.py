"""T-B-18 — Helpers de pagination + tri.

Conventions de l'API publique :

    GET /api/v1/<resource>?page=1&per_page=50&sort=hits:desc

- `page` (≥1, default 1)
- `per_page` (1..200, default 50)
- `sort` : `field:direction` où direction ∈ {asc, desc}, field doit
  appartenir à la `sort_whitelist` de l'endpoint. Si non whitelisté,
  on retourne 422 (validation_error).

Helpers exposés :
- `PaginationParams` : Annotated/Depends
- `parse_sort(sort, whitelist, default_field, default_dir)` : retourne
  `(field, direction)` validé
- `slice_for_page(page, per_page)` : retourne `(limit, offset)` SQL
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import HTTPException, Query

# ---------------------------------------------------------------------------
# Pagination params
# ---------------------------------------------------------------------------

PageParam = Annotated[
    int,
    Query(
        ge=1,
        description="Index de la page (1-indexed).",
    ),
]

PerPageParam = Annotated[
    int,
    Query(
        ge=1,
        le=200,
        description="Nombre d'items par page. Plafonné à 200.",
    ),
]


@dataclass(frozen=True)
class PaginationParams:
    page: int
    per_page: int

    @property
    def limit(self) -> int:
        return self.per_page

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.per_page


def pagination(
    page: PageParam = 1,
    per_page: PerPageParam = 50,
) -> PaginationParams:
    """FastAPI dependency factory."""
    return PaginationParams(page=page, per_page=per_page)


# ---------------------------------------------------------------------------
# Sort
# ---------------------------------------------------------------------------

SortDirection = Literal["asc", "desc"]


def parse_sort(
    sort: str | None,
    *,
    whitelist: set[str],
    default_field: str,
    default_dir: SortDirection = "desc",
) -> tuple[str, SortDirection]:
    """Parse `field:direction` ou `field` (sans direction → default_dir).

    Lève HTTPException 422 si :
    - format invalide (plus d'un `:`)
    - field absent de la whitelist
    - direction != asc/desc
    """
    if not sort:
        return default_field, default_dir

    parts = sort.split(":")
    if len(parts) > 2:
        raise HTTPException(
            status_code=422,
            detail=f"sort must be 'field' or 'field:direction', got {sort!r}",
        )
    field = parts[0]
    direction = parts[1].lower() if len(parts) == 2 else default_dir

    if field not in whitelist:
        sorted_wl = ", ".join(sorted(whitelist))
        raise HTTPException(
            status_code=422,
            detail=f"sort field {field!r} not allowed. Allowed: {sorted_wl}",
        )
    if direction not in ("asc", "desc"):
        raise HTTPException(
            status_code=422,
            detail=f"sort direction must be 'asc' or 'desc', got {direction!r}",
        )
    # mypy : direction est ici un str, on cast au Literal après check
    return field, direction  # type: ignore[return-value]


SortQueryParam = Annotated[
    str | None,
    Query(
        description=(
            "Tri sur la liste, format `field:direction` (direction ∈ {asc, desc}). "
            "Les champs autorisés dépendent de l'endpoint — un champ non "
            "whitelisté retourne 422."
        ),
        examples=["hits:desc", "created_at:asc"],
    ),
]
