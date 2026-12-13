"""Settings du service standalone."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

JWT_SECRET_MIN_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    log_level: str = Field(default="INFO")

    # T-B-20 — Format des logs : "console" (dev, lisible) ou "json" (prod,
    # parsable par Loki/Datadog/Filebeat). Le binding request_id +
    # path/method/status/duration_ms est ajouté automatiquement par
    # le middleware AccessLogMiddleware.
    log_format: str = Field(default="console", pattern="^(console|json)$")
    slow_request_log_ms: float = Field(default=1000.0, ge=0)

    # Seuil de log pour les requêtes DuckDB. 0 = désactivé. À utiliser via
    # ``logs_analyzer.observability.slow_query.timed_query`` autour des
    # `conn.execute(...)` chauds (aggregator notamment) pour identifier ce
    # qu'il faut matérialiser ou indexer.
    slow_db_query_log_ms: float = Field(default=500.0, ge=0)

    # Stockage : un fichier .duckdb par session + 1 sqlite pour la métadata
    data_dir: str = Field(default="/app/data")

    # CORS — autoriser le frontend standalone + l'audit-seo
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3990",
            "http://localhost:3088",  # audit-seo frontend
            "http://host.docker.internal:3088",
        ]
    )

    # Limite upload (taille fichier après décompression possible)
    max_upload_bytes: int = Field(default=2 * 1024 * 1024 * 1024)  # 2 GB

    # Quotas cumulés d'uploads acceptés. 0 = désactivé.
    max_session_upload_bytes: int = Field(default=100 * 1024 * 1024 * 1024, ge=0)
    max_project_upload_bytes: int = Field(default=1024 * 1024 * 1024 * 1024, ge=0)

    # Plafond décompression gzip (bombe protection). Défaut 20 GB.
    max_decompressed_bytes: int = Field(default=20 * 1024 * 1024 * 1024)

    # Plafonds archives uploadées : évite les ZIP/RAR avec énormément
    # d'entrées minuscules qui saturent CPU/inodes avant même le parsing.
    max_archive_members: int = Field(default=10_000, ge=1)
    max_archive_extracted_files: int = Field(default=1_000, ge=1)

    # Ratio max de décompression (compressed bytes vs decompressed bytes).
    # Au-delà de ce ratio après le 1er MB décompressé, on suspecte une bombe.
    max_compression_ratio: float = Field(default=100.0)

    # Fuseau horaire assumé par défaut quand un parser ne l'expose pas.
    # Apache combined sans tz, ou logs JSON avec timestamp naïf → on log un
    # warning et on bascule sur cette tz. Format : nom IANA ("Europe/Paris",
    # DST géré via zoneinfo) ou offset ISO ("+02:00").
    default_log_timezone: str = Field(default="UTC")

    # Unité du champ temps de réponse en fin de ligne Apache/Nginx combined.
    # - "auto" : détection déterministe — valeur décimale ("0.005") =
    #   secondes (Nginx $request_time), valeur entière = microsecondes
    #   (Apache %D). Plus d'heuristique sur la magnitude : un %D de 500 µs
    #   n'est plus interprété comme 500 s (audit P1 — TTFB).
    # - "s" / "ms" / "us" : force l'unité, ex. "s" pour un Apache %T entier.
    apache_response_time_unit: str = Field(default="auto", pattern="^(auto|s|ms|us)$")

    # ----- T-B-11 — Auth + rate limiting ------------------------------------
    # Mode auth : si True, toute requête (hors /health) doit présenter
    # un header `X-API-Key` listé dans `api_keys`. Désactivé par défaut en
    # dev pour permettre à audit-seo en local de consommer.
    auth_required: bool = Field(default=False)

    # Liste de clés API valides. Format opaque (UUID, b64, etc.).
    api_keys: list[str] = Field(default_factory=list)

    # Limites token bucket par IP (refill linéaire / minute).
    rate_limit_read_per_minute: int = Field(default=60)
    rate_limit_write_per_minute: int = Field(default=30)
    rate_limit_upload_per_minute: int = Field(default=5)
    # Upload résumable par chunks (protocole /uploads) : un fichier de
    # 723 Mo = ~90 PUT de 8 Mo — le bucket ``write`` (30/min) le tuait en
    # plein vol (bug « chunk 429 »). Quota dédié : 120 req/min ≈ 1 Go/min.
    rate_limit_upload_chunk_per_minute: int = Field(default=120)
    # SQL Explorer : quota dédié, plus restrictif. Une query peut être lourde
    # (jusqu'à ``sql_console_timeout_s``) et ouvre une connexion DuckDB
    # exclusive — éviter qu'un user en spamme un par seconde.
    rate_limit_sql_per_minute: int = Field(default=10)

    # Désactiver tout rate limiting (utile en CI/local).
    rate_limit_enabled: bool = Field(default=True)

    # Phase 3.4 — backend distribué du rate limiting. Vide = token bucket
    # en mémoire process (OK à 1 worker ; en gunicorn multi-workers les
    # quotas seraient multipliés par le nombre de workers). En prod :
    # "redis://redis:6379/2" (DB 2 — 0/1 sont prises par Celery).
    # Si Redis devient injoignable au runtime : fail-open vers la mémoire.
    rate_limit_redis_url: str = Field(default="")

    # Phase 3.4 — CIDRs des reverse-proxies de confiance. X-Forwarded-For
    # n'est honoré que si le pair TCP direct appartient à l'une de ces
    # plages ; on prend alors le premier hop non-trusted depuis la droite.
    # Défaut : plages privées + loopback (proxy docker-compose / nginx
    # interne). Mettre [] pour ignorer XFF totalement.
    trusted_proxies: list[str] = Field(
        default_factory=lambda: [
            "127.0.0.0/8",
            "::1/128",
            "10.0.0.0/8",
            "172.16.0.0/12",
            "192.168.0.0/16",
            "fc00::/7",
        ]
    )

    # Phase 4.3 étape 2 — mode tenancy strict. False (défaut) : un user JWT
    # non-admin SANS membership garde l'accès cross-tenant historique
    # (compat MVP single-admin). True : sans membership = accès à AUCUNE
    # session / projet — deny-by-default multi-tenant. À activer une fois
    # les memberships provisionnés pour tous les utilisateurs non-admin.
    tenancy_strict: bool = Field(default=False)

    # ----- T-B-50 — JWT auth (single-admin MVP) -----------------------------
    # Secret HS256 utilisé pour signer access + refresh tokens. **Doit** être
    # fixé en prod (chaîne aléatoire >= 32 caractères — enforce par le
    # ``field_validator`` plus bas). Laisser vide en dev désactive la
    # délivrance de JWT (les endpoints /auth/* renvoient 503).
    jwt_secret: str = Field(default="")
    jwt_access_token_ttl_minutes: int = Field(default=60, ge=1)
    jwt_refresh_token_ttl_days: int = Field(default=7, ge=1)
    # Issuer + audience embarqués dans les JWT. Permet de rejeter un token
    # émis par une autre instance qui partagerait par erreur le même secret.
    jwt_issuer: str = Field(default="logs-analyzer")
    jwt_audience: str = Field(default="logs-analyzer")

    # Admin unique pour le MVP single-user. Le mot de passe est stocké en
    # pré-haché Argon2 (généré via ``python -m logs_analyzer.services.auth_service
    # hash <password>``). Si les deux sont vides, `/auth/login` renvoie 503.
    admin_email: str = Field(default="")
    admin_password_argon2: str = Field(default="")

    # ----- Phase 6.6 — diffusion e-mail des rapports (SMTP) ----------------
    # Off par défaut : si ``smtp_host`` est vide, l'endpoint d'envoi
    # répond 503. STARTTLS (``smtp_use_tls``) recommandé. L'expéditeur
    # tombe sur ``smtp_user`` puis ``admin_email`` si ``smtp_from`` vide.
    smtp_host: str = Field(default="")
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: str = Field(default="")
    smtp_password: str = Field(default="")
    smtp_from: str = Field(default="")
    smtp_use_tls: bool = Field(default=True)

    # ----- Phase 4.6 — OpenTelemetry (traces distribuées) ------------------
    # Off par défaut : nécessite le groupe extra ``otel`` installé
    # (opentelemetry-sdk + exporter OTLP + instrumentations). Si activé
    # sans les libs, le bootstrap loggue un warning et reste no-op.
    otel_enabled: bool = Field(default=False)
    otel_service_name: str = Field(default="logs-analyzer")
    otel_exporter_otlp_endpoint: str = Field(default="http://localhost:4317")
    # Ratio d'échantillonnage parent-based (0 = aucune trace, 1 = toutes).
    otel_traces_sampler_ratio: float = Field(default=1.0, ge=0.0, le=1.0)
    # Environnement de déploiement (attribut resource ``deployment.environment``).
    otel_environment: str = Field(default="dev")

    # ----- Phase 4.4 — base metadata : dialecte cible ----------------------
    # Vide (défaut) → SQLite (fichier ``metadata_db_path()``). Une URL
    # ``postgresql://user:pass@host/db`` bascule vers PostgreSQL (backend
    # d'exécution câblé aux étapes suivantes du chantier). Sert dès
    # maintenant à ``metadata_dialect()`` pour la couche d'abstraction.
    metadata_db_url: str = Field(default="")

    @field_validator("jwt_secret")
    @classmethod
    def _validate_jwt_secret(cls, value: str) -> str:
        """Refuse un ``JWT_SECRET`` non vide mais trop court. La chaîne vide
        reste autorisée (auth désactivée en dev → /auth/* renvoie 503), mais
        si l'opérateur en configure une, on enforce >= 32 caractères pour
        éviter qu'un secret type "changeme" ne passe en prod sans garde-fou."""
        if value and len(value) < JWT_SECRET_MIN_LENGTH:
            raise ValueError(
                f"JWT_SECRET must be at least {JWT_SECRET_MIN_LENGTH} characters "
                f"(got {len(value)}). Generate one with: python -c 'import secrets; "
                f"print(secrets.token_urlsafe(48))'"
            )
        return value

    # ----- T-B-07 — IP ranges service ---------------------------------------
    # Sous-répertoire de data_dir où sont mis en cache les JSON CIDR.
    ip_ranges_cache_subdir: str = Field(default="ip_ranges_cache")

    # Refresh asynchrone toutes les N heures. 0 = désactive (utile tests/CI).
    ip_ranges_refresh_hours: float = Field(default=6.0)

    # Désactive le démarrage de la task au lifespan (utile tests).
    ip_ranges_autostart: bool = Field(default=True)

    # Timeout HTTP des requêtes vers les sources (Google/OpenAI/Perplexity).
    ip_ranges_fetch_timeout_s: float = Field(default=10.0)

    # ----- T-B-08 — FCrDNS pipeline -----------------------------------------
    # Plafond de lookups DNS distincts par session (anti-DOS).
    fcrdns_max_lookups_per_session: int = Field(default=5000)
    # Timeout par lookup DNS.
    fcrdns_timeout_s: float = Field(default=3.0)
    # Concurrence max de lookups DNS (semaphore).
    fcrdns_concurrency: int = Field(default=50)

    # ----- T-B-10 — Celery async ingest --------------------------------------
    # URL broker + backend résultats. Defaults pointent sur le service redis
    # défini dans docker-compose. Redis=DB 0, results=DB 1 pour isolation.
    celery_broker_url: str = Field(default="redis://localhost:6379/0")
    celery_result_backend: str = Field(default="redis://localhost:6379/1")

    # Mode "eager" : exécute les tasks dans le process appelant (utile en
    # tests, et en CI où Redis n'est pas démarré).
    celery_task_always_eager: bool = Field(default=False)

    # Sous-répertoire de data_dir pour les uploads en cours d'ingestion.
    # Le worker Celery doit pouvoir y accéder ; en docker-compose, le
    # volume `data` est partagé entre web et worker.
    upload_staging_subdir: str = Field(default="uploads")

    # Sous-repertoire de data_dir pour les fichiers d'exports async.
    export_jobs_subdir: str = Field(default="exports")

    # Plafond de lignes par export async.
    max_export_rows: int = Field(default=1_000_000, ge=1)

    # ----- EXT-4 — URL normalization (tracking params strip) ----------------
    tracking_params_strip_enabled: bool = Field(default=True)
    tracking_params_strip: list[str] = Field(
        default_factory=lambda: [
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
    )

    # ----- Phase C — CrawlObserver API client -------------------------------
    # URL de base de l'instance CrawlObserver (ex: http://127.0.0.1:8899). Si
    # vide, l'API sera lue depuis ~/.crawlobserver-api.json (fichier de
    # découverte écrit automatiquement par CrawlObserver à chaque démarrage).
    crawlobserver_base_url: str = Field(default="")

    # Auth : soit API key (header Authorization: Bearer ...) soit Basic auth.
    crawlobserver_api_key: str | None = Field(default=None)
    crawlobserver_basic_user: str | None = Field(default=None)
    crawlobserver_basic_password: str | None = Field(default=None)

    # Timeout HTTP par défaut (secondes). Les téléchargements d'export
    # peuvent dépasser ; ils utilisent un timeout dédié plus grand.
    crawlobserver_timeout_s: float = Field(default=30.0, gt=0)
    crawlobserver_export_timeout_s: float = Field(default=600.0, gt=0)

    # User-Agent du crawl de référence. Googlebot Smartphone par défaut :
    # les sites full-JS avec prerender pour robots (ex. un site Next.js ou SPA)
    # détectent « Googlebot » dans l'UA pour servir le HTML rendu — sans
    # ça le crawler reçoit la coquille JS sans liens et le maillage
    # observé est faux (crawl × logs incomparables).
    crawlobserver_user_agent: str = Field(
        default=(
            "Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X Build/MMB29P) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.6478.126 "
            "Mobile Safari/537.36 (compatible; Googlebot/2.1; "
            "+http://www.google.com/bot.html)"
        )
    )

    # ----- T-B-37 — SQL editor sandbox --------------------------------------
    # Activation de l'editeur SQL. Off par defaut en prod (read-only mais
    # potentiellement coûteux + risque d'eventail d'acces aux logs).
    sql_console_enabled: bool = Field(default=False)
    sql_console_max_rows: int = Field(default=10_000, ge=1, le=100_000)
    sql_console_timeout_s: float = Field(default=30.0, gt=0)
    # Plafond mémoire DuckDB par session SQL (ex. "512MB", "1GB"). Empêche
    # qu'une cross-join ou une window function mal écrite consomme toute la
    # RAM du worker. None = pas de limite (déconseillé en prod).
    sql_console_memory_limit: str | None = Field(default="512MB")
    # Plafond threads DuckDB par session SQL. Bornage cpu pour ne pas saturer
    # la machine quand plusieurs queries tournent en parallèle.
    sql_console_threads: int = Field(default=2, ge=1, le=16)

    # ----- Phase 2 / 3 — Google integrations (GSC + GA4) --------------------
    # On reutilise le pattern Service Account de la pipeline audit-seo : un
    # JSON de cle SA partage entre tous les sessions / projets, autorise
    # individuellement sur chaque propriete GSC / GA4 dans leurs UI Google
    # respectives. Pas de flow OAuth navigateur => pas de callback, pas de
    # refresh token a stocker / chiffrer.
    google_service_account_file: str = Field(
        default="/secrets/google-sa.json",
        description="Chemin du JSON Service Account (monte en lecture seule).",
    )

    # ----- T-B-56 — Lifecycle DuckDB + Parquet froid ------------------------
    # Tâche Celery beat quotidienne : exporte les hits > ``retention_hot_days``
    # en parquet sous ``cold/{session_id}/{yyyy-mm}.parquet``, supprime les
    # lignes correspondantes de la DB hot, puis VACUUM ANALYZE. La lecture
    # union (hot + cold) est exposée via
    # ``services.storage_lifecycle.query_session_all_hits``.
    lifecycle_enabled: bool = Field(
        default=False,
        description=(
            "Active le tick lifecycle (archivage + compaction). Off par "
            "défaut : nécessite Celery beat actif et un dossier ``cold/`` "
            "writeable. LIMITATION CONNUE (audit P0.4) : les agrégateurs "
            "métier ne lisent que la table hot ``log_hits`` — les hits "
            "archivés en parquet disparaissent des timelines, KPI, "
            "comparaisons et alertes (seul ``query_session_all_hits`` fait "
            "l'union hot+cold). N'activer qu'en connaissance de cause, "
            "tant que la couche de lecture unifiée n'est pas en place."
        ),
    )
    retention_hot_days: int = Field(
        default=90,
        ge=1,
        description=(
            "Au-delà de N jours, les hits sont déplacés de DuckDB vers "
            "parquet (cold). Choisir en fonction des dashboards qui "
            "interrogent encore le hot : 90j couvre la plupart des recipes "
            "SEO sans payer le coût read_parquet à chaque query."
        ),
    )
    retention_cold_days: int = Field(
        default=0,
        ge=0,
        description=(
            "Au-delà de N jours, les fichiers parquet froids sont supprimés "
            "(0 = jamais, comportement par défaut). À régler selon les "
            "obligations légales / RGPD du déploiement."
        ),
    )
    cold_storage_subdir: str = Field(
        default="cold",
        description=(
            "Sous-répertoire de ``data_dir`` qui héberge les parquets "
            "froids, structurés ``cold/{session_id}/{yyyy-mm}.parquet``."
        ),
    )

    # ----- T-B-57 — Log sources distantes (S3 / GCS / Azure / SFTP) ---------
    # Clé Fernet (url-safe base64, 44 chars) qui chiffre les credentials de
    # ``log_sources.config_encrypted``. Vide = pas de création / lecture de
    # sources possible (les endpoints /log-sources renvoient 503). Générer
    # avec ``python -c 'from cryptography.fernet import Fernet;
    # print(Fernet.generate_key().decode())'``.
    log_sources_encryption_key: str = Field(default="")

    # Sous-répertoire de ``data_dir`` où les fichiers téléchargés depuis une
    # source distante sont mis en cache avant ingestion. Vidé après ingest
    # par le worker, comme ``upload_staging_subdir``.
    remote_ingest_subdir: str = Field(default="remote_ingest")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def data_dir() -> Path:
    p = Path(get_settings().data_dir)
    p.mkdir(parents=True, exist_ok=True)
    (p / "sessions").mkdir(parents=True, exist_ok=True)
    return p


def export_jobs_dir() -> Path:
    """Repertoire ou sont stockes les exports async prets au download."""
    p = data_dir() / get_settings().export_jobs_subdir
    p.mkdir(parents=True, exist_ok=True)
    return p


def session_db_path(session_id: str) -> Path:
    return data_dir() / "sessions" / f"{session_id}.duckdb"


def metadata_db_path() -> Path:
    return data_dir() / "metadata.sqlite"


def ip_ranges_cache_dir() -> Path:
    """Répertoire où sont sauvegardés les JSON CIDR (T-B-07)."""
    p = data_dir() / get_settings().ip_ranges_cache_subdir
    p.mkdir(parents=True, exist_ok=True)
    return p


def upload_staging_dir() -> Path:
    """Répertoire où sont stockés les uploads avant ingest async (T-B-10)."""
    p = data_dir() / get_settings().upload_staging_subdir
    p.mkdir(parents=True, exist_ok=True)
    return p


def remote_ingest_dir(source_id: str | None = None) -> Path:
    """T-B-57 — staging local des fichiers téléchargés depuis une source
    distante (S3/GCS/Azure/SFTP). Avec ``source_id`` : sous-répertoire
    isolé par source pour ne pas mélanger les fichiers entre runs concurrents."""
    p = data_dir() / get_settings().remote_ingest_subdir
    if source_id:
        p = p / source_id
    p.mkdir(parents=True, exist_ok=True)
    return p


def cold_storage_dir(session_id: str | None = None) -> Path:
    """T-B-56 — répertoire des parquets froids.

    Avec ``session_id`` : retourne ``cold/{session_id}/`` (créé). Sans :
    retourne la racine ``cold/`` (créé). Le format des fichiers est
    ``{yyyy-mm}.parquet`` pour partitionner par mois et permettre
    l'expiration via ``retention_cold_days``.
    """
    p = data_dir() / get_settings().cold_storage_subdir
    if session_id:
        p = p / session_id
    p.mkdir(parents=True, exist_ok=True)
    return p
