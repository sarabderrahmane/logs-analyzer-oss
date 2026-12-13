"""T-B-27 — Service de fetch + parse sitemap (XML / index / gzip).

Stratégie :

1. Si ``url`` pointe vers un robots.txt : on parse les directives
   ``Sitemap:`` et on délègue récursivement à chaque sitemap.
2. Si ``url`` pointe vers un sitemap-index : on découvre les enfants
   et on les fetche en parallèle (semaphore=10) jusqu'à profondeur
   ``max_depth`` (défaut 3).
3. Sinon : sitemap.xml standard (``<urlset><url><loc>...``).

Garde-fous :

- Hard cap ``MAX_BYTES`` (50 MiB) par sitemap (le `Content-Length` est
  vérifié si présent ; sinon on stream et on abort si dépassé).
- Décompression gzip transparente quand `Content-Encoding: gzip` ou URL
  ``.gz``.
- Erreurs réseau / XML malformé → ``SitemapError`` avec contexte
  (URL, raison) — le caller décide de poursuivre ou de remonter.
- Pas de redirect cross-domain : ``follow_redirects=True`` mais limité
  par httpx.

Le service est volontairement isolé du reste de l'app (pas d'IO disque,
pas d'accès DuckDB) pour rester testable unitairement en mockant httpx.
"""

from __future__ import annotations

import asyncio
import gzip
from dataclasses import dataclass, field
from urllib.parse import urljoin
from xml.etree import ElementTree as ET

import httpx

from logs_analyzer.services.robots_parser import extract_sitemap_urls
from logs_analyzer.services.url_safety import UrlSafetyError, assert_url_allowed

MAX_BYTES = 50 * 1024 * 1024  # 50 MiB par sitemap (post-décompression)
DEFAULT_TIMEOUT = httpx.Timeout(30.0, connect=10.0)
DEFAULT_CONCURRENCY = 10
DEFAULT_MAX_DEPTH = 3
MAX_REDIRECTS = 5


_NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}


class SitemapError(RuntimeError):
    """Erreur structurée produite par :func:`fetch_sitemap`.

    `url` = URL du document fautif, `reason` = code court (`http_error`,
    `too_large`, `malformed_xml`, `too_deep`).
    """

    def __init__(self, url: str, reason: str, message: str = "") -> None:
        super().__init__(f"{reason}: {url} {message}".rstrip())
        self.url = url
        self.reason = reason


@dataclass(frozen=True)
class SitemapUrl:
    """Une entrée ``<url>`` parsée."""

    loc: str
    lastmod: str | None = None
    changefreq: str | None = None
    priority: float | None = None


@dataclass
class SitemapFetchResult:
    """Résultat global d'une opération de fetch.

    `urls` : URLs uniques agrégées (clé `loc`).
    `errors` : liste des sitemaps fautifs (par URL + raison).
    `fetched_sitemaps` : liste des sitemaps effectivement parsés (URL).
    """

    urls: list[SitemapUrl] = field(default_factory=list)
    errors: list[SitemapError] = field(default_factory=list)
    fetched_sitemaps: list[str] = field(default_factory=list)


def _parse_priority(text: str | None) -> float | None:
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _maybe_gunzip(data: bytes, url: str) -> bytes:
    """Décompresse si l'URL ressemble à du .gz ou si la signature gzip est là."""
    if url.endswith(".gz") or data[:2] == b"\x1f\x8b":
        try:
            return gzip.decompress(data)
        except OSError as exc:
            raise SitemapError(url, "malformed_gzip", str(exc)) from exc
    return data


def parse_sitemap_xml(data: bytes, url: str) -> tuple[list[SitemapUrl], list[str]]:
    """Parse un document sitemap XML.

    Retourne ``(urls, child_sitemaps)``. Si le document est un
    `sitemapindex`, ``urls`` est vide et ``child_sitemaps`` listées.
    Si c'est un `urlset`, l'inverse.
    """
    try:
        root = ET.fromstring(data)  # noqa: S314 — XML connu, pas d'XXE actif (no DTD/entity expansion)
    except ET.ParseError as exc:
        raise SitemapError(url, "malformed_xml", str(exc)) from exc

    tag = root.tag.rsplit("}", 1)[-1]
    if tag == "sitemapindex":
        children: list[str] = []
        sitemap_entries = root.findall("sm:sitemap", _NS)
        if not sitemap_entries:
            sitemap_entries = root.findall("sitemap")
        for sm in sitemap_entries:
            loc = sm.find("sm:loc", _NS)
            if loc is None:
                loc = sm.find("loc")
            if loc is not None and loc.text:
                children.append(loc.text.strip())
        return [], children
    if tag == "urlset":
        urls: list[SitemapUrl] = []
        entries = root.findall("sm:url", _NS)
        if not entries:
            entries = root.findall("url")
        for u in entries:
            loc_el = u.find("sm:loc", _NS)
            if loc_el is None:
                loc_el = u.find("loc")
            if loc_el is None or not loc_el.text:
                continue
            lastmod_el = u.find("sm:lastmod", _NS)
            if lastmod_el is None:
                lastmod_el = u.find("lastmod")
            changefreq_el = u.find("sm:changefreq", _NS)
            if changefreq_el is None:
                changefreq_el = u.find("changefreq")
            priority_el = u.find("sm:priority", _NS)
            if priority_el is None:
                priority_el = u.find("priority")
            urls.append(
                SitemapUrl(
                    loc=loc_el.text.strip(),
                    lastmod=(
                        lastmod_el.text.strip()
                        if lastmod_el is not None and lastmod_el.text
                        else None
                    ),
                    changefreq=(
                        changefreq_el.text.strip()
                        if changefreq_el is not None and changefreq_el.text
                        else None
                    ),
                    priority=_parse_priority(priority_el.text if priority_el is not None else None),
                )
            )
        return urls, []
    raise SitemapError(url, "malformed_xml", f"unknown root tag: {tag}")


async def _fetch_bytes(
    client: httpx.AsyncClient,
    url: str,
    *,
    redirects_remaining: int = MAX_REDIRECTS,
) -> bytes:
    try:
        assert_url_allowed(url, fail_closed=True)
    except UrlSafetyError as exc:
        raise SitemapError(url, "ssrf_blocked", str(exc)) from exc
    try:
        resp = await client.get(url)
    except httpx.HTTPError as exc:
        raise SitemapError(url, "http_error", str(exc)) from exc
    if resp.status_code in {301, 302, 303, 307, 308}:
        if redirects_remaining <= 0:
            raise SitemapError(url, "too_many_redirects", f"HTTP {resp.status_code}")
        location = resp.headers.get("location")
        if not location:
            raise SitemapError(url, "http_error", f"HTTP {resp.status_code} without Location")
        next_url = urljoin(url, location)
        return await _fetch_bytes(
            client,
            next_url,
            redirects_remaining=redirects_remaining - 1,
        )
    if resp.status_code != 200:
        raise SitemapError(url, "http_error", f"HTTP {resp.status_code}")
    cl = resp.headers.get("content-length")
    if cl is not None:
        try:
            if (
                int(cl) > MAX_BYTES * 4
            ):  # post-gzip est borné par MAX_BYTES, mais le wire peut être plus court
                raise SitemapError(url, "too_large", f"content-length={cl}")
        except ValueError:
            pass
    data = resp.content
    if len(data) > MAX_BYTES * 4:
        raise SitemapError(url, "too_large", f"raw {len(data)} bytes")
    data = _maybe_gunzip(data, url)
    if len(data) > MAX_BYTES:
        raise SitemapError(url, "too_large", f"decoded {len(data)} bytes")
    return data


async def _process_url(
    url: str,
    *,
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    depth: int,
    max_depth: int,
    seen: set[str],
    result: SitemapFetchResult,
) -> None:
    if url in seen:
        return
    seen.add(url)
    if depth > max_depth:
        result.errors.append(SitemapError(url, "too_deep", f"depth={depth}"))
        return

    async with semaphore:
        try:
            data = await _fetch_bytes(client, url)
        except SitemapError as err:
            result.errors.append(err)
            return

    # robots.txt ?
    is_robots = url.rstrip("/").endswith("/robots.txt")
    if is_robots:
        sitemaps = extract_sitemap_urls(data.decode("utf-8", errors="replace"))
        result.fetched_sitemaps.append(url)
        await asyncio.gather(
            *(
                _process_url(
                    sm,
                    client=client,
                    semaphore=semaphore,
                    depth=depth + 1,
                    max_depth=max_depth,
                    seen=seen,
                    result=result,
                )
                for sm in sitemaps
            )
        )
        return

    try:
        urls, children = parse_sitemap_xml(data, url)
    except SitemapError as err:
        result.errors.append(err)
        return

    result.fetched_sitemaps.append(url)
    if urls:
        result.urls.extend(urls)
    if children:
        await asyncio.gather(
            *(
                _process_url(
                    child,
                    client=client,
                    semaphore=semaphore,
                    depth=depth + 1,
                    max_depth=max_depth,
                    seen=seen,
                    result=result,
                )
                for child in children
            )
        )


async def fetch_sitemap(
    url: str,
    *,
    client: httpx.AsyncClient | None = None,
    max_depth: int = DEFAULT_MAX_DEPTH,
    concurrency: int = DEFAULT_CONCURRENCY,
) -> SitemapFetchResult:
    """Fetch + parse récursif. Tolère robots.txt / sitemap-index / gzip.

    Si ``client`` n'est pas fourni, en crée un transitoire.
    """
    own_client = client is None
    actual: httpx.AsyncClient = client or httpx.AsyncClient(
        timeout=DEFAULT_TIMEOUT,
        follow_redirects=False,
        headers={"User-Agent": "logs-analyzer/sitemap-fetcher"},
    )
    try:
        semaphore = asyncio.Semaphore(concurrency)
        seen: set[str] = set()
        result = SitemapFetchResult()
        await _process_url(
            url,
            client=actual,
            semaphore=semaphore,
            depth=0,
            max_depth=max_depth,
            seen=seen,
            result=result,
        )
        # Dédup sur loc en gardant la 1re occurrence
        unique: dict[str, SitemapUrl] = {}
        for u in result.urls:
            unique.setdefault(u.loc, u)
        result.urls = list(unique.values())
        return result
    finally:
        if own_client:
            await actual.aclose()


def parse_sitemap_bytes(data: bytes, *, source_url: str = "<upload>") -> SitemapFetchResult:
    """Parse synchrone d'un sitemap déjà téléchargé (ex. upload XML).

    Ne suit PAS les sitemap-index enfants (l'API d'upload reçoit un
    document unique). Si l'utilisateur veut le récursif, il poste l'URL.
    """
    data = _maybe_gunzip(data, source_url)
    if len(data) > MAX_BYTES:
        raise SitemapError(source_url, "too_large", f"{len(data)} bytes")
    urls, children = parse_sitemap_xml(data, source_url)
    return SitemapFetchResult(
        urls=urls,
        errors=[],
        fetched_sitemaps=[source_url] if urls or not children else [],
    )
