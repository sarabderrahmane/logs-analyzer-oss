"""EXT-4 / Bug #2 (2026-05-25) — Normalisation des URLs pour le hash.

Deux usages :

1. :func:`normalize_url_query(query, strip_keys)` retire des clés de
   tracking d'une querystring **sans toucher à l'ordre des autres clés**.
   Utilisé par l'ingester pour stocker un ``url_query`` propre dans
   ``log_hits.url_query``.

2. :func:`canonicalize_for_hash(path, query, strip_keys)` produit une
   **forme canonique stable** ``(path, query)`` destinée uniquement au
   hash ``url_full_hash`` :

   - trailing slash retiré (sauf root ``/``)
   - clés de tracking retirées
   - clés restantes triées alphabétiquement

   But : faire matcher ``/foo`` ↔ ``/foo/`` ↔ ``/foo?a=1&b=2`` ↔
   ``/foo?b=2&a=1`` ↔ ``/foo?utm_source=x`` dans le hash, ce qui débloque
   les cross-joins logs ↔ GSC ↔ sitemap. Sinon une URL exposée par GSC
   avec slash final et un hit log sans slash → 2 hashes différents → 0
   overlap (bug rapporté 2026-05-25 sur dataset client réel : 50+ URLs
   en commun, ``gsc_and_logs=1``).

   La fonction est idempotente : ré-appeler sur sa sortie ne change rien.
"""

from __future__ import annotations


def normalize_url_query(query: str, strip_keys: list[str]) -> str:
    """Retire les ``strip_keys`` (case-insensitive) d'une querystring.

    Préserve l'ordre des clés non strippées. Préserve les flags sans ``=``
    (ex. ``foo&bar``).
    """
    if not query or not strip_keys:
        return query
    strip_low = {k.lower() for k in strip_keys}
    out: list[str] = []
    for token in query.split("&"):
        if not token:
            continue
        if "=" in token:
            k, _ = token.split("=", 1)
            if k.lower() in strip_low:
                continue
        out.append(token)
    return "&".join(out)


def canonicalize_for_hash(
    path: str,
    query: str,
    strip_keys: list[str] | None = None,
) -> tuple[str, str]:
    """Forme canonique ``(path, query)`` à hasher pour matcher logs ↔ GSC.

    Règles :

    - ``path`` : si ≠ ``/`` et termine par ``/``, on retire le slash
      final (``/foo/`` → ``/foo``). Le path vide devient ``/``.
    - ``query`` : on retire les clés de tracking (``strip_keys``,
      défaut :data:`DEFAULT_TRACKING_PARAMS`), case-insensitive, puis on
      trie les clés restantes alphabétiquement. Les flags sans ``=`` sont
      conservés et triés comme les autres.

    Sans changer ``log_hits.url_query`` ou ``gsc_pages.url_query`` (qui
    gardent leur forme brute), le hash devient stable cross-source.
    """
    keys = strip_keys if strip_keys is not None else DEFAULT_TRACKING_PARAMS
    if not path:
        path = "/"
    elif path != "/" and path.endswith("/"):
        path = path.rstrip("/") or "/"
    stripped = normalize_url_query(query or "", keys)
    if stripped:
        # Tri stable par clé (avant le premier ``=`` ; sinon le token entier).
        tokens = [t for t in stripped.split("&") if t]
        tokens.sort(key=lambda t: t.split("=", 1)[0].lower())
        stripped = "&".join(tokens)
    return path, stripped


# ---------------------------------------------------------------------------
# Liste par défaut des clés de tracking à strip — exposée en :data: pour que
# Settings la consomme via ``Field(default_factory=...)``.
# ---------------------------------------------------------------------------

DEFAULT_TRACKING_PARAMS: list[str] = [
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "utm_id",
    "fbclid",
    "gclid",
    "msclkid",
    "mc_cid",
    "mc_eid",
    "yclid",
    "_ga",
    "ref",
]
