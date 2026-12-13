"""T-B-29 — Filtres URL communs (glob / regex / section).

Trois familles partagées par les endpoints analytics listants
(top-urls, orphans, stale, sample-hits, by-template, etc.) :

- ``url_glob``: pattern SQL ``LIKE`` direct (``%`` = wildcard, ``_`` = single
  char). Pas de regex côté serveur, donc pas de risque ReDoS.
- ``url_regex``: regex Python compilable, exécutée en SQL via DuckDB
  ``regexp_matches``. ReDoS guard heuristique sur la pré-compilation.
- ``section``: liste comma-séparée de préfixes (``blog,produit``) →
  équivalent à ``url_path LIKE '/blog%' OR url_path LIKE '/produit%'``.

Helpers :

- :func:`url_filters_query` : `Annotated` Query params à brancher dans
  une signature FastAPI via ``params: UrlFilters = Depends(url_filters_query)``.
- :func:`build_url_clause(filters)` : retourne ``(sql_fragment, params)``
  prêt à injecter dans une clause `WHERE` (toujours combiné avec ``AND``
  côté caller).

Validation :
- regex compilable (`re.compile`) → 422 sinon.
- longueur ≤ 500 chars + max 12 niveaux de nesting (heuristique
  anti-backtracking quadratique).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Query

from logs_analyzer.api._segment_resolve import named_segment_params

# ---------------------------------------------------------------------------
# Types & constantes
# ---------------------------------------------------------------------------

_SECTION_RE = re.compile(r"^[a-zA-Z0-9_\-]{1,64}$")
_MAX_REGEX_LEN = 500
_MAX_NESTING = 12

# Phase 6.2 étape 2 — filtre sur une métrique externe (table
# url_metrics). Expression ``nom op valeur`` : marge>=50,
# categorie=peinture, nom~contient. Les opérateurs d'ordre exigent une
# valeur numérique ; = et != comparent value_num si la valeur est
# numérique, value_text sinon ; ~ = contient (ILIKE, texte).
# NB : l'ordre déclaré compte — >= et <= doivent précéder >, <, =.
_METRIC_OPS: tuple[str, ...] = (">=", "<=", "!=", ">", "<", "=", "~")
_METRIC_NAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
_METRIC_VALUE_MAX = 200


def parse_metric_filter(expr: str) -> tuple[str, list[object]]:
    """Traduit une expression metric_filter en semi-jointure SQL.

    Retourne ``(clause, params)`` où la clause restreint ``log_hits``
    aux URLs possédant la métrique ET satisfaisant la condition. Lève
    422 sur toute syntaxe invalide.
    """
    expr = expr.strip()
    op = next((o for o in _METRIC_OPS if o in expr), None)
    if op is None:
        raise HTTPException(
            status_code=422,
            detail=(
                "metric_filter invalid: expected 'name op value' with op in "
                f"{', '.join(_METRIC_OPS)}"
            ),
        )
    name, _, raw_value = expr.partition(op)
    name = name.strip()
    value = raw_value.strip()
    if not _METRIC_NAME_RE.match(name):
        raise HTTPException(status_code=422, detail=f"metric_filter: invalid metric name {name!r}")
    if not value or len(value) > _METRIC_VALUE_MAX:
        raise HTTPException(status_code=422, detail="metric_filter: value missing or too long")

    num: float | None = None
    try:
        num = float(value.replace(",", "."))
    except ValueError:
        num = None

    cond: str
    params: list[object]
    if op in (">", "<", ">=", "<="):
        if num is None:
            raise HTTPException(
                status_code=422,
                detail=f"metric_filter: operator {op} requires a numeric value",
            )
        cond, params = f"value_num {op} ?", [num]
    elif op == "~":
        cond, params = "value_text ILIKE ?", [f"%{value}%"]
    elif num is not None:  # = ou != numérique
        cond, params = f"value_num {op} ?", [num]
    else:  # = ou != texte
        cond = "value_text = ?" if op == "=" else "value_text <> ?"
        params = [value]

    # S608 : ``cond`` vient d'un ensemble FERMÉ de littéraux construits
    # ci-dessus (opérateur validé contre _METRIC_OPS, valeurs toujours
    # passées en paramètres liés) — aucune donnée utilisateur n'entre
    # dans le texte SQL.
    clause = f"url_full_hash IN (SELECT url_full_hash FROM url_metrics WHERE metric = ? AND {cond})"  # noqa: S608
    return clause, [name, *params]


@dataclass(frozen=True)
class UrlFilters:
    """Conteneur des filtres optionnels appliqués aux requêtes log_hits."""

    url_glob: str | None = None
    url_regex: str | None = None
    sections: tuple[str, ...] = ()
    # T-B-54 phase 2 — filtre vhost. ``None`` = pas de filtre (toutes
    # valeurs y compris ``host IS NULL`` pour les sessions pré-T-B-54).
    host: str | None = None


def _validate_regex(pattern: str) -> None:
    """Garde-fou anti-ReDoS minimaliste.

    Stratégie :
    - longueur bornée,
    - nesting de groupes/quantifieurs borné,
    - compile-test (catch ``re.error``).
    """
    if len(pattern) > _MAX_REGEX_LEN:
        raise HTTPException(
            status_code=422,
            detail=f"url_regex too long (>{_MAX_REGEX_LEN} chars)",
        )
    nesting = 0
    max_nesting = 0
    for ch in pattern:
        if ch == "(":
            nesting += 1
            max_nesting = max(max_nesting, nesting)
        elif ch == ")":
            nesting = max(0, nesting - 1)
    if max_nesting > _MAX_NESTING:
        raise HTTPException(
            status_code=422,
            detail=f"url_regex too nested (>{_MAX_NESTING} groups deep)",
        )
    try:
        re.compile(pattern)
    except re.error as exc:
        raise HTTPException(
            status_code=422,
            detail=f"url_regex invalid: {exc}",
        ) from exc


def validate_regex_filter(pattern: str) -> None:
    """Valide un filtre regex expose par un endpoint analytics."""
    _validate_regex(pattern)


def _validate_section(value: str) -> str:
    if not _SECTION_RE.match(value):
        raise HTTPException(
            status_code=422,
            detail=f"section invalid: {value!r}",
        )
    return value


def _parse_sections(raw: str | None) -> tuple[str, ...]:
    if not raw:
        return ()
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if not parts:
        return ()
    if len(parts) > 32:
        raise HTTPException(
            status_code=422,
            detail="section: max 32 sections",
        )
    return tuple(_validate_section(p) for p in parts)


# ---------------------------------------------------------------------------
# Dependency
# ---------------------------------------------------------------------------


def url_filters_query(
    url_glob: Annotated[
        str | None,
        Query(
            max_length=200,
            description=(
                "Pattern SQL LIKE — `%` et `_` autorisés. Ex. `/blog/%`. S'applique à `url_path`."
            ),
        ),
    ] = None,
    url_regex: Annotated[
        str | None,
        Query(
            max_length=_MAX_REGEX_LEN,
            description=(
                "Regex POSIX (DuckDB regexp_matches). Pré-compilée côté serveur "
                "(garde-fou ReDoS heuristique : longueur + nesting bornés)."
            ),
        ),
    ] = None,
    section: Annotated[
        str | None,
        Query(
            max_length=512,
            description=(
                "Liste comma-separated de prefixes de section, ex. `blog,produit`. "
                "Equivaut a `url_path LIKE '/blog%' OR ...`."
            ),
        ),
    ] = None,
    host: Annotated[
        str | None,
        Query(
            max_length=255,
            description=(
                "T-B-54 — filtre vhost. Egalité stricte sur la colonne ``host`` "
                "de ``log_hits`` (peuplée depuis le préfixe vhost Apache ou le "
                "champ JSON ``Host``/``server_name``). Les sessions pré-T-B-54 "
                "ont ``host IS NULL`` : passer ce paramètre les exclut."
            ),
        ),
    ] = None,
    named: Annotated[dict[str, str] | None, Depends(named_segment_params)] = None,
) -> UrlFilters:
    """Dependency FastAPI commune à tous les endpoints listants.

    Phase 6.1 étape 2 — ``?segment_id=`` : les paramètres du segment
    nommé servent de défauts, tout paramètre explicite garde la main.
    """
    if named:
        url_glob = url_glob if url_glob is not None else named.get("url_glob")
        url_regex = url_regex if url_regex is not None else named.get("url_regex")
        section = section if section is not None else named.get("section")
        host = host if host is not None else named.get("host")
    if url_regex is not None:
        _validate_regex(url_regex)
    return UrlFilters(
        url_glob=url_glob,
        url_regex=url_regex,
        sections=_parse_sections(section),
        host=host or None,
    )


def build_host_clause(host: str | None) -> tuple[str, list[object]]:
    """T-B-54 — fragment SQL ``host = ?`` ou vide si pas de filtre.

    Utilisé par ``_segment_clause`` pour les requêtes log_hits ; les
    aggregators qui ciblent d'autres tables (sitemap, gsc, crawl_pages)
    ne l'utilisent pas — elles n'ont pas de colonne ``host``.
    """
    if not host:
        return "", []
    return "host = ?", [host]


def build_log_hits_clause(filters: UrlFilters) -> tuple[str, list[object]]:
    """T-B-54 — combine ``build_url_clause`` + ``build_host_clause`` pour
    les endpoints qui interrogent ``log_hits`` directement (pas via
    ``_segment_clause``).

    Évite d'avoir à composer manuellement les deux clauses dans chaque
    handler. Les callers ciblant une autre table (sitemap, gsc, crawl)
    continuent d'utiliser ``build_url_clause`` qui ignore le host filter.
    """
    url_clause, params = build_url_clause(filters)
    host_clause, host_params = build_host_clause(filters.host)
    if not host_clause:
        return url_clause, params
    if not url_clause:
        return host_clause, list(host_params)
    return f"{url_clause} AND {host_clause}", list(params) + host_params


UrlFiltersDep = Annotated[UrlFilters, Query()]


# ---------------------------------------------------------------------------
# SQL builder
# ---------------------------------------------------------------------------


def build_url_clause(
    filters: UrlFilters,
    *,
    column: str = "url_path",
) -> tuple[str, list[object]]:
    """Construit un fragment SQL ``(... AND ... AND ...)`` + params.

    Si aucun filtre n'est actif : fragment vide et params=[]. Le caller
    concatène lui-même avec un éventuel ``WHERE`` existant.
    """
    pieces: list[str] = []
    params: list[object] = []

    if filters.url_glob is not None:
        pieces.append(f"{column} LIKE ?")
        params.append(filters.url_glob)

    if filters.url_regex is not None:
        pieces.append(f"regexp_matches({column}, ?)")
        params.append(filters.url_regex)

    if filters.sections:
        # `LIKE '/section%'` pour chaque section, en OR.
        sub = " OR ".join([f"{column} LIKE ?"] * len(filters.sections))
        pieces.append(f"({sub})")
        for s in filters.sections:
            params.append(f"/{s}%")

    if not pieces:
        return "", []
    return " AND ".join(pieces), params
