"""T-B-30 — comparaison de périodes (`?from=&to=&compare_to=`).

Pattern : 2 fenêtres temporelles (current + previous), chacune calculée
en isolant le filtre `date BETWEEN x AND y` au niveau aggregator.
Le résultat enrichi prend la forme :

    {
      "current":  { ... aggregator output },
      "previous": { ... aggregator output },
      "delta_pct": { metric: pct }
    }

Helpers :
- :func:`parse_period_params` : valide et extrait `(from_, to_, prev_from, prev_to)`,
  rejette périodes qui se chevauchent ou ordres invalides → 422.
- :func:`compute_deltas` : pour un dict de métriques numériques, calcule
  ``(curr - prev) / prev * 100`` (None si prev=0).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from fastapi import HTTPException


@dataclass(frozen=True)
class PeriodPair:
    """Période courante + (optionnellement) précédente."""

    current_from: str | None  # YYYY-MM-DD
    current_to: str | None
    previous_from: str | None = None
    previous_to: str | None = None

    @property
    def has_previous(self) -> bool:
        return self.previous_from is not None and self.previous_to is not None


def _parse_iso_date(s: str, *, name: str) -> date:
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"{name} must be ISO YYYY-MM-DD, got {s!r}",
        ) from exc


def parse_period_params(
    from_: str | None,
    to_: str | None,
    compare_to: str | None,
) -> PeriodPair:
    """Parse `?from=&to=&compare_to=A:B`.

    `compare_to` est de la forme ``YYYY-MM-DD:YYYY-MM-DD``. Validation :
    - dates ISO valides,
    - from_ <= to_,
    - prev_from <= prev_to,
    - les 2 périodes ne se chevauchent pas (sinon 422).
    """
    if from_ is not None and to_ is not None:
        d_from = _parse_iso_date(from_, name="from")
        d_to = _parse_iso_date(to_, name="to")
        if d_from > d_to:
            raise HTTPException(status_code=422, detail="from > to")
    elif from_ is not None or to_ is not None:
        raise HTTPException(
            status_code=422,
            detail="from and to must both be provided (or neither)",
        )
    else:
        d_from = d_to = None  # type: ignore[assignment]

    prev_from = prev_to = None
    if compare_to is not None:
        if ":" not in compare_to:
            raise HTTPException(
                status_code=422,
                detail="compare_to must be 'YYYY-MM-DD:YYYY-MM-DD'",
            )
        a, b = compare_to.split(":", 1)
        d_pf = _parse_iso_date(a, name="compare_to.from")
        d_pt = _parse_iso_date(b, name="compare_to.to")
        if d_pf > d_pt:
            raise HTTPException(status_code=422, detail="compare_to.from > compare_to.to")
        if d_from is not None and d_to is not None and not (d_pt < d_from or d_pf > d_to):
            raise HTTPException(
                status_code=422,
                detail="compare_to overlaps current period",
            )
        prev_from = a
        prev_to = b

    return PeriodPair(
        current_from=from_,
        current_to=to_,
        previous_from=prev_from,
        previous_to=prev_to,
    )


def compute_deltas(
    current: dict[str, Any] | None,
    previous: dict[str, Any] | None,
    *,
    fields: list[str],
) -> dict[str, float | None]:
    """Pour chaque champ numérique listé, calcule ``(c - p) / p * 100``."""
    out: dict[str, float | None] = {}
    if not current or not previous:
        return dict.fromkeys(fields)
    for f in fields:
        c = current.get(f)
        p = previous.get(f)
        if not isinstance(c, int | float) or not isinstance(p, int | float):
            out[f] = None
            continue
        if p == 0:
            out[f] = None
            continue
        out[f] = round((c - p) / p * 100, 2)
    return out
