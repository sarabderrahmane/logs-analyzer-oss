"""T-B-18 — Schéma générique `Page[T]` pour les endpoints listants.

Forme stable :

    {
      "items":    [T, T, ...],
      "total":    142,         // count complet (pas que la page)
      "page":     1,           // 1-indexed
      "per_page": 50,
      "pages":    3,           // total // per_page (arrondi sup)
      "has_next": true,
      "has_prev": false
    }

`page` et `per_page` proviennent des query params normalisés ; les
endpoints les valident via `LimitParam`/`PaginationParams` côté
`api/_pagination.py`.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class Page[T](BaseModel):
    """Réponse paginée générique."""

    items: list[T]
    total: int = Field(..., ge=0)
    page: int = Field(..., ge=1)
    per_page: int = Field(..., ge=1)
    pages: int = Field(..., ge=0)
    has_next: bool
    has_prev: bool

    @classmethod
    def build(
        cls,
        *,
        items: list[T],
        total: int,
        page: int,
        per_page: int,
    ) -> Page[T]:
        """Construit une `Page` en calculant les flags has_next/has_prev."""
        pages = (total + per_page - 1) // per_page if per_page > 0 else 0
        return cls(
            items=items,
            total=total,
            page=page,
            per_page=per_page,
            pages=pages,
            has_next=page < pages,
            has_prev=page > 1,
        )
