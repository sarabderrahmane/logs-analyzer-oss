"""T-B-57 phase 3 — Connecteur HTTP / Cloudflare Logpush.

Pattern « manifest + files » : on appelle un endpoint qui décrit
les fichiers disponibles, puis on télécharge ceux qu'on n'a pas vus.

Config attendue (dict en clair, déchiffré par
:mod:`services.source_registry`) :

- ``manifest_url`` (str, requis) : endpoint GET qui renvoie un objet
  JSON ``{"files": [{"url": "...", "name": "..."}, ...]}``. Le ``name``
  doit être unique et lex-orderable — c'est lui qui sert de cursor.
  Si le serveur renvoie un tableau brut (sans clé ``files``), on
  l'accepte aussi pour la compat la plus large.
- ``bearer_token`` (str, optionnel) : ``Authorization: Bearer …`` envoyé
  sur les deux requêtes (manifest ET download). Cas d'usage : API
  Cloudflare Logpull / Logpush GraphQL.
- ``basic_user`` / ``basic_password`` (str, optionnel) : Basic auth en
  alternative au bearer.
- ``headers`` (dict[str, str], optionnel) : headers supplémentaires
  (ex. ``CF-Access-Client-Id`` pour passer un tunnel Cloudflare
  Access). Mergés sur les requêtes.
- ``suffix`` (str, optionnel) : filtre Python sur ``name``.
- ``max_files_per_run`` (int, défaut 100).
- ``timeout_s`` (float, défaut 30).

Cursor : dernier ``name`` lex-ordered descendu. Le serveur peut renvoyer
les fichiers dans n'importe quel ordre — on trie côté client avant de
filtrer par cursor. Mêmes garanties d'avancement que les autres
connecteurs : le cursor monte jusqu'au dernier ``name`` listé, suffix
ou erreurs réseau ne le bloquent pas.

Cloudflare Logpush : pour configurer un endpoint Logpush « HTTP »
côté Cloudflare (qui POSTe les logs vers notre service), c'est l'autre
direction ; ici on est en mode *pull*. Le pattern manifest convient
aux jobs Logpush configurés avec destination R2/S3 qu'on liste via
l'API CF, ou à n'importe quel endpoint custom du déployeur.
"""

from __future__ import annotations

import contextlib
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import structlog

log = structlog.get_logger()
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


@dataclass(frozen=True)
class PullResult:
    files: list[Path]
    new_cursor: str | None
    bytes_downloaded: int


def _build_headers(config: dict[str, Any]) -> dict[str, str]:
    headers: dict[str, str] = {"User-Agent": "logs-analyzer/0.5"}
    extra = config.get("headers")
    if extra:
        if not isinstance(extra, dict):
            raise ValueError("http config: 'headers' must be a dict")
        headers.update({str(k): str(v) for k, v in extra.items()})
    if config.get("bearer_token"):
        headers["Authorization"] = f"Bearer {config['bearer_token']}"
    return headers


def _build_auth(config: dict[str, Any]) -> httpx.BasicAuth | None:
    user = config.get("basic_user")
    password = config.get("basic_password")
    if user and password:
        return httpx.BasicAuth(user, password)
    return None


def _parse_manifest(payload: Any) -> list[dict[str, str]]:
    """Normalise un manifest : accepte ``{"files": [...]}`` ou un array
    brut. Chaque entrée doit avoir ``url`` et ``name`` (str).
    Retourne la liste triée par ``name`` (lex ASC)."""
    items = payload.get("files") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        raise ValueError("http manifest: expected an array of {url, name} objects")
    normalized: list[dict[str, str]] = []
    for entry in items:
        if not isinstance(entry, dict):
            raise ValueError("http manifest: entries must be objects")
        url = entry.get("url")
        name = entry.get("name")
        if not isinstance(url, str) or not isinstance(name, str):
            raise ValueError("http manifest: each entry needs string 'url' and 'name'")
        normalized.append({"url": url, "name": name})
    return sorted(normalized, key=lambda e: e["name"])


def pull_new_objects(
    config: dict[str, Any],
    *,
    cursor: str | None,
    target_dir: Path,
) -> PullResult:
    manifest_url = config.get("manifest_url")
    if not manifest_url:
        raise ValueError("HTTP config missing required field: manifest_url")
    suffix = config.get("suffix") or ""
    max_files = int(config.get("max_files_per_run") or 100)
    timeout = float(config.get("timeout_s") or 30.0)
    target_dir.mkdir(parents=True, exist_ok=True)

    headers = _build_headers(config)
    auth = _build_auth(config)

    with httpx.Client(timeout=timeout, headers=headers, auth=auth, follow_redirects=True) as cli:
        resp = cli.get(manifest_url)
        resp.raise_for_status()
        try:
            payload = resp.json()
        except ValueError as exc:
            raise ValueError(f"HTTP manifest: invalid JSON from {manifest_url}") from exc
        entries = _parse_manifest(payload)
        log.info(
            "http_connector.manifest_fetched",
            url=manifest_url,
            cursor_in=cursor,
            listed=len(entries),
        )

        # Skippe tout ce qui est ≤ cursor.
        if cursor:
            entries = [e for e in entries if e["name"] > cursor]

        files: list[Path] = []
        bytes_total = 0
        new_cursor = cursor

        for entry in entries[:max_files]:
            new_cursor = entry["name"]
            if suffix and not entry["name"].endswith(suffix):
                continue
            safe_name = entry["name"].replace("/", "__").replace("\\", "__")
            dest = target_dir / safe_name
            try:
                with cli.stream("GET", entry["url"]) as dl:
                    dl.raise_for_status()
                    with dest.open("wb") as fh:
                        for chunk in dl.iter_bytes(chunk_size=64 * 1024):
                            fh.write(chunk)
            except Exception as exc:
                log.warning(
                    "http_connector.download_failed",
                    url=entry["url"],
                    name=entry["name"],
                    error=str(exc),
                )
                continue
            with contextlib.suppress(OSError):
                bytes_total += dest.stat().st_size
            files.append(dest)

    return PullResult(files=files, new_cursor=new_cursor, bytes_downloaded=bytes_total)
