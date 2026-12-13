"""T-B-16 — Schémas analytics retournés par les endpoints `/sessions/{id}/...`."""

from __future__ import annotations

from pydantic import BaseModel, Field, RootModel


class StatsSummary(BaseModel):
    """Réponse de `GET /sessions/{id}/stats`."""

    total_hits: int = 0
    unique_urls: int = 0
    unique_ips: int = 0
    window_start: str | None = None
    window_end: str | None = None
    window_days: int = 0


class BotFamilyStat(BaseModel):
    """Une ligne de `GET /sessions/{id}/bots`."""

    bot_family: str
    hits: int
    verified: int
    spoofed: int
    inconclusive: int = Field(
        default=0,
        description=(
            "Hits dont l'authenticité n'a pas pu être tranchée (timeout DNS, "
            "IP privée, ranges non chargées). Ni verified ni spoofed."
        ),
    )
    avg_response_ms: float | None = Field(
        default=None,
        description="Temps de réponse moyen en ms (DOUBLE) ou null si pas de mesures.",
    )


class TimelinePoint(BaseModel):
    """Point d'une timeline jour-par-jour."""

    day: str = Field(..., description="ISO date YYYY-MM-DD (UTC)")
    hits: int


class PartialDay(BaseModel):
    """Phase 6.3 — un jour intermédiaire à couverture horaire incomplète."""

    date: str
    hours_present: int
    missing_hours: list[int] = Field(default_factory=list)


class DuplicateDay(BaseModel):
    """Phase 6.3 étape 3 — jour concentrant des hits dupliqués."""

    date: str
    duplicate_hits: int


class HostCoverage(BaseModel):
    """Phase 6.3 étape 3 — couverture d'un vhost sur sa propre fenêtre."""

    host: str
    hits: int
    days_present: int
    days_expected: int
    first_day: str
    last_day: str


class ArrivalLagFile(BaseModel):
    """Phase 6.3 étape 4 — retard d'arrivée d'un fichier ingéré."""

    file_name: str
    window_end: str
    ingested_at: str
    lag_hours: float
    parsed_hits: int


class ArrivalLag(BaseModel):
    """Phase 6.3 étape 4 — fraîcheur de la collecte (retard d'arrivée).

    Écart entre le dernier événement d'un fichier et son ingestion. Une
    médiane élevée = des logs livrés tardivement → le « aujourd'hui » du
    produit reflète en réalité des données d'il y a plusieurs jours.
    """

    files_measured: int
    median_lag_hours: float
    p90_lag_hours: float
    max_lag_hours: float
    late_threshold_hours: int
    late_files: int
    late_pct: float
    most_recent_event: str
    most_recent_ingest: str
    files: list[ArrivalLagFile] = Field(default_factory=list)
    files_truncated: bool = False


class FormatUsage(BaseModel):
    """Phase 6.3 étape 5 — un format de log détecté sur la session."""

    detected_format: str
    files: int
    parsed_hits: int
    first_ingest: str
    last_ingest: str


class RejectionFile(BaseModel):
    """Phase 6.3 étape 5 — fichier au taux de rejet anormalement élevé."""

    file_name: str
    detected_format: str
    rejected_lines: int
    total_lines: int
    rejected_pct: float
    ingested_at: str


class FormatDrift(BaseModel):
    """Phase 6.3 étape 5 — dérive de format des logs.

    Plusieurs formats détectés sur une même session, ou des fichiers au
    taux de rejet élevé, trahissent un changement de format qui casse
    silencieusement l'extraction des champs.
    """

    formats: list[FormatUsage] = Field(default_factory=list)
    multiple_formats: bool = False
    rejection_threshold_pct: float = 5.0
    high_rejection_files: list[RejectionFile] = Field(default_factory=list)
    overall_rejected_pct: float = 0.0
    files_measured: int = 0


class CoverageReport(BaseModel):
    """Réponse de `GET /sessions/{id}/coverage` (phase 6.3).

    Complétude temporelle de la collecte : un jour de logs manquant
    fausse silencieusement timelines, KPI et comparaisons.

    Étape 3 : duplications (même ligne ingérée plusieurs fois — double
    upload, rotation qui se chevauche) et couverture par host (vhost
    dont la livraison s'est arrêtée en cours de fenêtre). ``hosts`` est
    vide quand le format de log n'expose pas de virtualhost.
    """

    window_start: str
    window_end: str
    days_expected: int
    days_present: int
    day_coverage_pct: float
    missing_days: list[str] = Field(default_factory=list)
    missing_days_truncated: bool = False
    partial_days: list[PartialDay] = Field(default_factory=list)
    partial_days_truncated: bool = False
    duplicate_hits: int = 0
    duplicate_pct: float = 0.0
    duplicate_days: list[DuplicateDay] = Field(default_factory=list)
    hosts: list[HostCoverage] = Field(default_factory=list)
    hosts_truncated: bool = False
    arrival_lag: ArrivalLag | None = None
    format_drift: FormatDrift | None = None


class StatusCodeDistribution(RootModel[dict[str, int]]):
    """Réponse de `GET /sessions/{id}/status-codes`.

    Clé : code HTTP en string ("200", "301"…). Valeur : count.
    """


class WasteBreakdown(BaseModel):
    """Réponse de `GET /sessions/{id}/waste`.

    Tous les `pct_*` sont des pourcentages (0 a 100) avec 2 decimales.
    """

    total: int = 0
    hits_4xx: int = 0
    hits_5xx: int = 0
    hits_3xx: int = 0
    hits_noindex: int = 0
    hits_with_params: int = 0
    hits_static: int = 0
    pct_4xx: float = 0.0
    pct_5xx: float = 0.0
    pct_3xx: float = 0.0
    pct_noindex: float = 0.0
    pct_with_params: float = 0.0
    pct_static: float = 0.0
    waste_pct: float = 0.0


class TopUrlRow(BaseModel):
    """Une ligne de `GET /sessions/{id}/top-urls`."""

    url_path: str
    hits: int
    days_crawled: int
    last_seen: str | None = None
    template: str | None = None
    indexable: bool | None = None


class CrawlFrequencyDistribution(BaseModel):
    """Réponse de `GET /sessions/{id}/frequency`."""

    bucket_24_plus: int = 0
    bucket_15_to_23: int = 0
    bucket_8_to_14: int = 0
    bucket_1_to_7: int = 0


class DashboardSummary(BaseModel):
    """Payload groupe pour le dashboard de detail session."""

    bots: list[BotFamilyStat] = Field(default_factory=list)
    waste: WasteBreakdown = Field(default_factory=WasteBreakdown)
    timeline: list[TimelinePoint] = Field(default_factory=list)
    frequency: CrawlFrequencyDistribution = Field(default_factory=CrawlFrequencyDistribution)
    top_urls: list[TopUrlRow] = Field(default_factory=list)


class SegmentStatusBuckets(BaseModel):
    """Distribution HTTP sur un segment filtre."""

    http_2xx: int = 0
    http_3xx: int = 0
    http_4xx: int = 0
    http_5xx: int = 0
    other: int = 0


class SegmentTemplateRow(BaseModel):
    """Top template dans un segment."""

    template: str
    hits: int = 0
    urls: int = 0
    avg_ttfb_ms: float | None = None


class SegmentSummary(BaseModel):
    """Preview rapide d'un segment avance Explore."""

    total_hits: int = 0
    unique_urls: int = 0
    unique_ips: int = 0
    googlebot_hits: int = 0
    avg_response_ms: float | None = None
    p50_response_ms: float | None = None
    p95_response_ms: float | None = None
    window_start: str | None = None
    window_end: str | None = None
    status: SegmentStatusBuckets = Field(default_factory=SegmentStatusBuckets)
    top_templates: list[SegmentTemplateRow] = Field(default_factory=list)


class TtfbByBotRow(BaseModel):
    """Ligne de `GET /sessions/{id}/ttfb`."""

    bot_family: str
    avg_ms: float | None = None
    p50_ms: float | None = None
    p95_ms: float | None = None
    hits: int = 0


class OrphanRow(BaseModel):
    """Ligne de `GET /sessions/{id}/orphans`."""

    url_path: str
    hits: int
    first_seen: str | None = None
    last_seen: str | None = None


class StaleRow(BaseModel):
    """Ligne de `GET /sessions/{id}/stale`."""

    url_path: str
    template: str | None = None
    total_hits: int = 0
    last_seen: str | None = None
    days_since: int = 0


class HitsByTemplateRow(BaseModel):
    """Ligne de `GET /sessions/{id}/by-template`."""

    template: str
    hits: int
    urls: int
    avg_ttfb_ms: float | None = None


class SampleHitRow(BaseModel):
    """T-B-24 — un hit brut retourné par `GET /sessions/{id}/sample-hits`.

    Vue debug : utile pour vérifier le parsing, repérer un client_ip
    suspect ou un user_agent atypique.
    """

    ts: str
    method: str
    url_path: str
    url_query: str | None = None
    status: int
    response_time_ms: int = 0
    bytes_sent: int = 0
    client_ip: str
    user_agent: str | None = None
    bot_family: str | None = None
    bot_subtype: str | None = None
    bot_verified: bool = False
    bot_spoofed: bool = False
    bot_verification: str | None = Field(
        default=None,
        description="État tri-valué : verified | spoofed | inconclusive | not_applicable.",
    )
    bot_verification_reason: str | None = None
    bot_verification_source: str | None = Field(
        default=None, description="ip_range | fcrdns | legacy | none."
    )


class MobileFirstRatio(BaseModel):
    """Réponse de `GET /sessions/{id}/mobile-first`."""

    mobile_hits: int = 0
    desktop_hits: int = 0
    total_html_hits: int = 0
    mobile_pct: float = 0.0
    desktop_pct: float = 0.0


# ---------------------------------------------------------------------------
# T-B-28 — sitemap coverage
# ---------------------------------------------------------------------------


class SitemapIngestRequest(BaseModel):
    """Body de `POST /sessions/{id}/sitemap` quand on ingère via URL."""

    url: str = Field(..., description="URL du sitemap.xml ou robots.txt à fetcher.")


class SitemapIngestResult(BaseModel):
    """Réponse de `POST /sessions/{id}/sitemap` (URL ou upload)."""

    urls_indexed: int = Field(..., description="Nombre d'URLs distinctes stockées.")
    fetched_sitemaps: list[str] = Field(default_factory=list)
    errors: list[dict[str, str]] = Field(
        default_factory=list,
        description="Sitemaps fautifs : chaque erreur a `url` + `reason`.",
    )


class DiscoveryUrl(BaseModel):
    """T-B-31 — une URL avec son TTD calculé."""

    url_path: str
    ttd_days: int


class DiscoveryBuckets(BaseModel):
    """T-B-31 — distribution TTD par buckets."""

    lt_1d: int = 0
    one_to_three_d: int = Field(default=0, alias="1_to_3d")
    three_to_seven_d: int = Field(default=0, alias="3_to_7d")
    seven_to_thirty_d: int = Field(default=0, alias="7_to_30d")
    gt_30d: int = 0

    model_config = {"populate_by_name": True}


class DiscoveryReport(BaseModel):
    """T-B-31 — réponse de `/sessions/{id}/discovery`."""

    per_url: list[DiscoveryUrl] = Field(default_factory=list)
    buckets: DiscoveryBuckets = Field(default_factory=DiscoveryBuckets)
    median_days: int | None = None
    count: int = 0


class SitemapLagRow(BaseModel):
    """T-B-36 — une ligne de `/sessions/{id}/sitemap-lag`."""

    url_path: str
    lastmod: str
    lag_days: int


class StatusTimelinePoint(BaseModel):
    """Une ligne du pivot status-codes/timeline (T-B-32)."""

    bucket_ts: str = Field(..., description="`YYYY-MM-DD` (day) ou `YYYY-MM-DDTHH:00` (hour).")
    http_2xx: int = 0
    http_3xx: int = 0
    http_4xx: int = 0
    http_5xx: int = 0
    total: int = 0


class SitemapCoverage(BaseModel):
    """Réponse de `GET /sessions/{id}/sitemap-coverage`.

    Tous les compteurs sont des URLs distinctes (pas des hits).
    """

    sitemap_url_count: int = 0
    crawled_url_count: int = 0
    in_sitemap_crawled: int = 0
    in_sitemap_not_crawled: int = 0
    crawled_not_in_sitemap: int = 0
    error_status_in_sitemap: int = 0
    coverage_pct: float = 0.0
