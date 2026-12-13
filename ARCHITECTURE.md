# Architecture overview

> This document gives a 360° view of how `logs-analyzer` is wired internally —
> what each module does, the data flow during ingestion, and the scaling
> envelope. Read [README.md](README.md) first for the user-facing perspective.

## High-level diagram

```mermaid
graph TB
  subgraph Client
    UI[Next.js frontend<br/>port 3990]
    Audit[audit-seo<br/>or any REST client]
  end

  subgraph Backend["Backend (FastAPI, Python 3.12)"]
    API[REST API<br/>port 8000/8990]
    Auth[Middleware<br/>API key + JWT Bearer]
    Workers[Celery worker<br/>+ beat]
    Bot[BotService singleton<br/>LRU 100k]
    IPRanges[IP ranges service<br/>refresh 6h]
    Sitemap[Sitemap service]
    Webhooks[Webhooks service]
    Alerts[Alert evaluator<br/>tick 5m]
  end

  subgraph Storage
    SQLite[(SQLite metadata<br/>cross-tenant)]
    DuckDB[(DuckDB per session<br/>per-tenant DB file)]
    Redis[(Redis<br/>broker + cache)]
  end

  subgraph External
    GoogleIP[Google IP ranges JSON]
    OpenAIIP[OpenAI IP ranges JSON]
    GSC[Google Search Console]
    Slack[Slack / Teams / HTTP]
  end

  UI --> API
  Audit --> API
  API --> Auth
  Auth --> Workers
  Workers --> DuckDB
  Workers --> SQLite
  Workers --> Bot
  Bot --> IPRanges
  IPRanges -->|HTTPS| GoogleIP
  IPRanges -->|HTTPS| OpenAIIP
  Workers --> Redis
  Alerts --> Webhooks
  Webhooks --> Slack
  API --> GSC
```

## Module map

| Module                                    | Responsibility                                        |
|-------------------------------------------|-------------------------------------------------------|
| `logs_analyzer.main`                      | FastAPI factory, lifespan, middleware stack           |
| `logs_analyzer.config`                    | pydantic-settings, env-driven                         |
| `logs_analyzer.metadata`                  | SQLite metadata (sessions, jobs, audit log)           |
| `logs_analyzer.migrations`                | Per-session DuckDB migrations + SQLite metadata       |
| `logs_analyzer.migrations_meta`           | Cross-session SQLite tables (schedules, insights, …)  |
| `logs_analyzer.api.*`                     | One router per domain                                 |
| `logs_analyzer.parsers`                   | Apache / Nginx / JSON / Cloudflare parsers            |
| `logs_analyzer.bot_verifier`              | UA classifier + IP-range matcher + FCrDNS             |
| `logs_analyzer.aggregator`                | DuckDB SQL queries (analytics, top URLs, waste, …)    |
| `logs_analyzer.aggregator_ai`             | AI-bot specific aggregations (GEO score, coverage)    |
| `logs_analyzer.ingester`                  | High-level ingest orchestration (parser → DuckDB)     |
| `logs_analyzer.storage`                   | DuckDB connection helpers + write paths               |
| `logs_analyzer.observability`             | Prometheus metrics, structlog                         |
| `logs_analyzer.middleware`                | Auth, rate-limit, request-id, deprecation, access-log |
| `logs_analyzer.services.tenancy`          | Projects + API keys (T-B-49)                          |
| `logs_analyzer.services.bot_service`      | Singleton BotService + LRU (T-B-55)                   |
| `logs_analyzer.services.webhooks`         | HMAC-signed outbound webhooks (T-B-52)                |
| `logs_analyzer.services.alerts`           | Declarative alerts + state machine (T-B-53)           |
| `logs_analyzer.services.auth_service`     | Password hashing + JWT issue/decode (T-B-50)          |
| `logs_analyzer.tasks`                     | Celery tasks (ingest, schedule, alerting tick)        |
| `logs_analyzer.services.google_credentials` | Google Search Console OAuth client (T-B-51)         |
| `logs_analyzer.services.storage_lifecycle` | Archive hot → cold Parquet + VACUUM (T-B-56)         |
| `logs_analyzer.services.secret_box`       | Fernet encrypt/decrypt for log-source secrets (T-B-57)|
| `logs_analyzer.services.source_registry`  | CRUD on encrypted log_sources (T-B-57)                |
| `logs_analyzer.connectors.s3`             | boto3 S3 pull (T-B-57)                                |
| `logs_analyzer.connectors.sftp`           | paramiko SFTP pull (T-B-58)                           |
| `logs_analyzer.connectors.gcs`            | google-cloud-storage pull                             |
| `logs_analyzer.connectors.az`             | azure-storage-blob pull                               |
| `logs_analyzer.connectors.http`           | HTTP manifest pull (Cloudflare Logpush, custom)       |
| `logs_analyzer.insights`                  | Cross-session pattern detection                       |

## Data flow — ingestion

```mermaid
sequenceDiagram
  participant Client
  participant API
  participant Stage as Staging FS
  participant Celery as Celery Worker
  participant Parser
  participant Bot as BotService
  participant Duck as DuckDB
  participant Meta as SQLite

  Client->>API: POST /sessions/{id}/upload<br/>multipart file
  API->>Stage: write upload (chunked)
  API->>Meta: jobs.create_job()
  API->>Celery: ingest_task.delay(job_id)
  API-->>Client: 202 + job_id

  Celery->>Stage: stream-read file (gzip aware)
  Celery->>Parser: parse(line)
  Parser-->>Celery: HitRow
  Celery->>Bot: verify_cached(ua, ip)
  Bot-->>Celery: (family, subtype, verified, spoofed)
  Celery->>Duck: bulk INSERT log_hits batch=10k
  Celery->>Meta: jobs.set_progress(percent)
  Celery->>Meta: sessions.set_status(processed)

  Client->>API: GET /sessions/{id}/stats
  API->>Duck: SELECT aggregations
  Duck-->>API: rows
  API-->>Client: JSON
```

## Storage tiers

- **Hot** : per-session DuckDB file under `data/sessions/<uuid>.duckdb`. One
  file per upload session ; columnar storage, fast aggregations.
- **Cross-tenant metadata** : single SQLite under `data/metadata.sqlite`
  holds projects, sessions, jobs, audit log, schedules, insights, alerts,
  webhooks. <100k rows total in practice ; SQLite is fine.
- **Cache** : Redis backs Celery and the IP-ranges service refresh state.
- **Cold tier (T-B-56, shipped)** : a daily Celery beat task archives hits
  older than `retention_hot_days` into `cold/{session_id}/{yyyy-mm}.parquet`
  (one Parquet per month, atomic merge on re-runs), then `DELETE` + `VACUUM`
  the hot DB. Queries that need the full historical window use
  `services.storage_lifecycle.query_session_all_hits(sql)` which materializes
  a temporary view `log_hits_all = log_hits ∪ read_parquet([cold/*])`. Off by
  default (`LIFECYCLE_ENABLED=false`).
- **Remote sources (T-B-57 / T-B-58)** : projects can register S3, GCS,
  Azure Blob, SFTP, or HTTP/Cloudflare-Logpush endpoints as `log_sources`.
  The config (credentials, bucket, prefix, manifest URL) is Fernet-encrypted
  at rest in `metadata.sqlite`. A `ingest_remote_task` Celery task pulls new
  objects by cursor (lex-ordered key for S3/GCS/Azure, filename for SFTP,
  manifest `name` for HTTP), drops them under `remote_ingest/{source_id}/`,
  and enqueues a normal `ingest_task` per file. Every kind in
  `SUPPORTED_KINDS` is now end-to-end wired.

## Multi-tenancy (T-B-49+)

```mermaid
graph LR
  Project1[Project A] --> SessionA1[session A1]
  Project1 --> SessionA2[session A2]
  Project2[Project B] --> SessionB1[session B1]
  Project1 --> APIKey1[API key A]
  Project2 --> APIKey2[API key B]
```

Each session is bound to exactly one project (FK ON DELETE SET NULL). The
API keys are scoped to a project ; an admin endpoint creates and revokes
them. The ``default`` project exists for backward compat with single-user
deployments — every session created via the legacy `/api/v1/sessions` route
attaches there.

## Auth modes

- **Single-user (default)** : `AUTH_REQUIRED=false`. Public API. Suitable for
  dev and trusted networks.
- **API key only** : `AUTH_REQUIRED=true` + `API_KEYS=…`. Header
  `X-API-Key: …`. Backward-compatible Phase 1 mode.
- **JWT Bearer (T-B-50)** : with `JWT_SECRET` set, `POST /api/v1/auth/login`
  returns an access + refresh JWT pair. Two credential sources are supported,
  in order :
  1. **DB users** — table `auth_users` (admin-managed via `POST /auth/users`).
     The role from the row (`admin` / `editor` / `viewer`) flows into the JWT.
  2. **Env-admin fallback** — `ADMIN_EMAIL` + `ADMIN_PASSWORD_ARGON2` are
     honored only when the email is **not** in `auth_users` (anti lock-out).

  Routes accept `Authorization: Bearer <jwt>` in addition to `X-API-Key`.
  The middleware refuses a malformed Bearer rather than falling back on API
  keys (avoids silent confusion when a client thinks it's logging in but
  isn't). Refresh tokens are **rotated** on every `POST /auth/refresh` : the
  consumed JTI is revoked in `auth_refresh_tokens` and a fresh refresh is
  issued. Replaying a consumed refresh returns 401 — basic stolen-token
  detection. A daily Celery beat task purges expired refresh rows.
- **Multi-user CRUD** — `POST/GET/DELETE/PATCH /api/v1/auth/users` exposed,
  protected by a `require_admin` dependency that decodes the Bearer JWT and
  checks `role == "admin"`.
- **RBAC fin (T-B-50)** : routes sensibles décorées par
  `Depends(require_role(...))` depuis `api/_rbac.py`. La première application
  est `DELETE /api/v1/sessions/{id}` (admin-only). Le mécanisme est :
  - `AUTH_REQUIRED=false` → bypass (dev/tests inchangés).
  - JWT Bearer → vérifie `role in allowed_roles`.
  - API-key statique → traitée comme admin-equivalent (scopes `{"*"}`).
  - API-key project-scoped → 403 sauf si le scope `*` est attribué.

  Le pattern est en place ; les 89 autres routes métier seront décorées
  incrémentalement quand chacune sera touchée — pas de big-bang.

## Scaling notes

| Layer            | Bottleneck                | Mitigation                                                |
|------------------|---------------------------|-----------------------------------------------------------|
| Ingest           | Single-thread parser      | Run multiple Celery workers ; one upload = one task       |
| DuckDB queries   | I/O on big sessions       | Use `LIMIT` aggressively, exploit `audit_url_facts`-type indexed views |
| Bot verify       | UA classification regex   | LRU cache 100k (T-B-55) ; ~95% hit rate after warm-up     |
| Webhooks         | Network latency           | Celery exponential retry 1m/5m/30m ; SSRF guard           |
| Alerts           | SQL aggregations every 5m | Beat tick + same flat-params as REST API ; DSL deferred   |
| Cross-tenant     | SQLite single writer      | Adequate up to ~500 projects ; switch to Postgres later   |

## What lives in the `data/` directory

```
data/
├── metadata.sqlite                       # cross-tenant — projects, sessions, jobs, audit_log
├── ip_ranges_cache/                      # JSON CIDR per operator (Google, OpenAI, …)
├── uploads/                              # staging area shared with Celery worker
├── remote_ingest/<source_id>/            # T-B-57/58 staging for S3/SFTP pulls
├── cold/<session_id>/<yyyy-mm>.parquet   # T-B-56 archive of hits > retention_hot_days
└── sessions/<uuid>.duckdb                # per-session hot DB
```

## Observability

- `/metrics` : Prometheus text format. Counters, histograms, gauges on HTTP,
  ingest, bot verification, Celery jobs.
- `/health` : liveness probe.
- `/health/ready` : readiness probe (FS writable, SQLite reachable, disk
  space ≥1GB).
- `/info` : feature flags, schema versions, last IP-ranges refresh timestamp.
- structlog with `request_id` + `path` + `method` + `status` + `duration_ms`
  bound on every line.

## Deployment topologies

- **Single host** : `docker compose -f docker-compose.prod.yml up -d` on a
  VPS (4 vCPU, 8 GB RAM, 100 GB disk). Comfortable up to ~10M hits/month.
- **Kubernetes** : 1 backend pod (HPA on CPU), 2-3 worker pods (HPA on queue
  depth), 1 Redis. PVC for `data/`. Liveness=`/health`,
  readiness=`/health/ready`. See `docs/deployment-k8s.md` (todo).
- **Air-gapped** : the prod image runs without network ; only IP-ranges
  fetching needs egress. Disable refresh with `IP_RANGES_REFRESH_HOURS=0`.

## Design choices we wrote down so we don't forget

- **No ORM** — raw SQL on DuckDB / SQLite via parametric queries. Faster,
  simpler, easier to audit for correctness.
- **No microservices** — one FastAPI app, one Celery worker, one Redis. Easy
  to operate on a single VPS.
- **Pydantic v2 everywhere** — input validation + OpenAPI schema generation +
  serialization in one place.
- **Per-session DuckDB file** — gives us perfect tenant isolation without
  having to retro-fit a schema-per-tenant Postgres setup.
- **AGPL-3.0** — chosen specifically to prevent closed-source forks. Anyone
  running a modified version as a network service must publish the source.
