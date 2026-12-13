Maintenant, j'ai un panorama complet du backend. Le code fait ~2100 LOC, 0 test, 17 endpoints. Je vais produire la roadmap backend exhaustive.

---

# Roadmap Backend — logs-analyzer best-in-class

## Vision technique cible (10 lignes)

Faire de logs-analyzer un service Python 3.12 / FastAPI **observable, async, multi-tenant, OSS-grade** capable d'absorber 100M+ hits par projet sur des sessions concurrentes, avec ingestion non bloquante (Celery + table jobs + progression streamée), sécurité (auth API key + JWT + RBAC, validation UUID, gzip-bomb guard), cohérence API (Pydantic strict sur 100% des endpoints, pagination/tri/filtres normalisés, OpenAPI typé pour `openapi-typescript`), différenciation IA (endpoints first-class `/ai-bots/*`, spoof radar, compliance robots.txt IA), et features marché à parité Botify (croisement sitemap.xml, GSC, comparaison de périodes, time-to-discover, CSV/Parquet export, alerting Slack, scheduling cron, ingestion S3/SFTP/Cloudflare Logpush). DuckDB reste le moteur analytique par session, mais avec couche Parquet froide + retention + compactation. Bot verifier devient un service stateful avec refresh asynchrone toutes les 6h, métriques Prometheus, FCrDNS effectivement câblé. Aucun raccourci : tests `pytest` + coverage ≥85%, `mypy --strict`, CI GitHub Actions, Dockerfile multi-stage, schéma DuckDB versionné par migrations.

---

## Récapitulatif

| Phase | Nb tâches | Effort total (j) | Objectif |
|---|---|---|---|
| 0 — Foundations | 14 | 28.5 | Tests, CI, sécurité critique, ingestion async, fix parsers |
| 1 — API complète + cohérence | 11 | 20.0 | Pydantic 100%, /api/v1, observabilité |
| 2 — Features SEO marché | 12 | 28.5 | Sitemap, périodes, filtres, exports, scheduling |
| 3 — Différenciation IA + Insights | 10 | 22.5 | Endpoints IA-first, anomaly detection, DSL filtres |
| 4 — Productisation OSS | 13 | 32.0 | Auth, multi-tenant, GSC, webhooks, S3/SFTP, Dockerfile prod |
| **Total** | **60** | **131.5 j** | |

---

## Phase 0 — Foundations (28.5 j)

### T-B-01
- **[Titre]** Mettre en place pytest + structure tests + fixtures
- **[Phase]** 0
- **[Effort]** 1.5 j
- **[Fichiers touchés]** `backend/tests/conftest.py`, `backend/tests/unit/test_smoke.py`, `backend/tests/fixtures/logs/apache_combined_sample.log`, `backend/tests/fixtures/logs/json_lines_sample.log`, `backend/tests/fixtures/logs/apache_with_tz.log`, `backend/tests/fixtures/logs/apache_gzip_bomb.gz`, `backend/tests/integration/conftest.py`, `backend/pyproject.toml`
- **[Dépendances]** —
- **[Description]** Créer l'arborescence `tests/{unit,integration,e2e}` avec fixtures partagées : `tmp_data_dir`, `client` (TestClient FastAPI), `session_factory`, fixtures de logs synthétiques (Apache combined, JSON lines, format avec timezone, fichier gzip légitime, fichier gzip bombe). Ajouter `pytest-cov`, `pytest-mock`, `pytest-httpx` aux deps dev.
- **[Acceptance criteria]** `pytest -q` passe sur ≥1 smoke test ; `--cov=logs_analyzer` reporte une coverage initiale ; CI peut consommer le rapport JUnit.
- **[Breaking changes]** non
- **[Risques]** Fichiers fixtures volumineux dans le repo → mitigation : générer à la volée via fixtures `pytest`.

### T-B-02
- **[Titre]** Configurer ruff + mypy --strict + pre-commit
- **[Phase]** 0
- **[Effort]** 1 j
- **[Fichiers touchés]** `backend/pyproject.toml`, `.pre-commit-config.yaml`, `backend/mypy.ini` (ou section pyproject)
- **[Dépendances]** —
- **[Description]** Étendre `pyproject.toml` avec configuration ruff complète (rules : E,F,W,I,UP,B,SIM,ASYNC,RUF), `mypy --strict` avec stubs pour `duckdb`, `httpx`. Mise en place pre-commit avec ruff format/check, mypy, end-of-file-fixer.
- **[Acceptance criteria]** `ruff check src tests` exit 0 ; `mypy --strict src` exit 0 ; pre-commit installable et bloquant.
- **[Breaking changes]** non
- **[Risques]** mypy strict peut révéler beaucoup d'erreurs → tâche T-B-03 prend en charge le typage des modules existants.

### T-B-03
- **[Titre]** Typer entièrement les modules existants (mypy --strict propre)
- **[Phase]** 0
- **[Effort]** 2 j
- **[Fichiers touchés]** tous les `*.py` sous `backend/src/logs_analyzer/`
- **[Dépendances]** T-B-02
- **[Description]** Annoter les retours `dict[str, Any]` du module aggregator avec des dataclasses/TypedDict typés (préparation Phase 1). Typer les générateurs `_instr`, `_verify_iter`. Retirer les `Any` flottants de `storage.query`.
- **[Acceptance criteria]** `mypy --strict` exit 0 ; aucune occurrence de `# type: ignore` non justifiée.
- **[Breaking changes]** non
- **[Risques]** Refactor agressif → couvrir avec tests T-B-04 d'abord.

### T-B-04
- **[Titre]** Tests unitaires parsers (Apache + JSON lines + dispatcher)
- **[Phase]** 0
- **[Effort]** 1.5 j
- **[Fichiers touchés]** `backend/tests/unit/parsers/test_apache_combined.py`, `backend/tests/unit/parsers/test_json_lines.py`, `backend/tests/unit/parsers/test_dispatcher.py`
- **[Dépendances]** T-B-01
- **[Description]** Cas : ligne valide, ligne corrompue, gzip stream, vhost prefix, response_time µs, response_time s, fichier vide, fichier > seuil échec parsing, dispatcher avec mix de formats (refuse), encodage Latin-1, ligne tronquée à 10 KB.
- **[Acceptance criteria]** ≥30 cas, coverage ≥95% sur `parsers/*.py`.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-05
- **[Titre]** Fix parser Apache : timezone-aware datetimes
- **[Phase]** 0
- **[Effort]** 1 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/parsers/apache_combined.py`, `backend/src/logs_analyzer/parsers/json_lines.py`, `backend/src/logs_analyzer/schema.py`, `backend/tests/unit/parsers/test_apache_timezone.py`
- **[Dépendances]** T-B-04
- **[Description]** Le regex `_APACHE_TS_RE` capture le `tz` mais le code ignore le groupe (`_tz`). Parser le `+0200` en `timedelta`, convertir en UTC avant retour. Stocker tous les `ts` en UTC dans DuckDB (déjà TIMESTAMP, ajouter colonne dérivée si besoin de timezone source). Mettre à jour `LogHit.ts: datetime` pour exiger `tzinfo`.
- **[Acceptance criteria]** Test passant : log avec `+0200` à 14:00:00 → ts UTC 12:00:00. Test négatif : log sans tz → assumé UTC avec warning structlog.
- **[Breaking changes]** Oui — DBs existantes ont des timestamps potentiellement décalés. Migration T-B-14 propose un re-ingest. Schema DuckDB inchangé (TIMESTAMP DuckDB est déjà UTC-naïf, mais on documente la convention).
- **[Risques]** Logs sans tz explicite → ambiguïté ; mitigation : exposer setting `default_log_timezone` au niveau session.

### T-B-06
- **[Titre]** Protéger l'ingestion contre les bombes gzip
- **[Phase]** 0
- **[Effort]** 0.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/parsers/dispatcher.py`, `backend/src/logs_analyzer/config.py`, `backend/tests/unit/parsers/test_gzip_bomb.py`
- **[Dépendances]** T-B-04
- **[Description]** Implémenter `_open_log_file` avec wrapper qui compte les octets décompressés et lève `ValueError` si `decompressed_bytes / compressed_bytes > 100` après le 1er MB OU si décompressé > `max_decompressed_bytes` (setting, default 20 GB). Stream-friendly via wrapper `io.RawIOBase` custom.
- **[Acceptance criteria]** Test fixture gzip bombe (10 KB compressés → 1 GB décompressés) lève `ValueError`. Test fixture gzip légitime (ratio 8:1) passe.
- **[Breaking changes]** non
- **[Risques]** Faux positifs sur logs très répétitifs → seuil ratio configurable.

### T-B-07
- **[Titre]** Cache disque IP ranges + cron refresh asynchrone
- **[Phase]** 0
- **[Effort]** 2 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/bot_verifier.py`, `backend/src/logs_analyzer/services/ip_ranges_service.py` (nouveau), `backend/src/logs_analyzer/main.py`, `backend/tests/unit/test_ip_ranges_service.py`
- **[Dépendances]** T-B-01, T-B-02
- **[Description]** Créer `IpRangesService` singleton avec : (1) chargement initial depuis `data/ip_ranges_cache/*.json`, (2) refresh async toutes les 6h via `asyncio.create_task` au startup, (3) écriture atomique sur disque, (4) métriques (sources OK/KO, taille store, dernière maj). Remplacer `fetch_ip_ranges()` direct dans `_build_verifier`. Le verifier reçoit le store partagé via DI.
- **[Acceptance criteria]** Test : cache disque chargé sans réseau → store rempli. Test : refresh tâche tournante poke un mock httpx 1× toutes les 6h. `/health` expose `ip_ranges_last_refresh_at` et nombre de CIDR par opérateur.
- **[Breaking changes]** non (interne)
- **[Risques]** Endpoints sources hors-service → fallback cache disque + warning structlog ; alerte si âge cache > 7j.

### T-B-08
- **[Titre]** Câbler FCrDNS dans le pipeline d'ingestion
- **[Phase]** 0
- **[Effort]** 2 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/ingester.py`, `backend/src/logs_analyzer/bot_verifier.py`, `backend/tests/unit/test_bot_verifier_fcrdns.py`
- **[Dépendances]** T-B-07
- **[Description]** L'ingester appelle aujourd'hui `verify_sync` → les bots Anthropic/Meta/Bytespider sont marqués "valides par défaut" sans aucune validation, créant des faux négatifs sur les spoofs. Refonte : étape post-insertion qui agrège les `(client_ip, family)` des bots sans IP range et exécute `fcrdns_check` en pool de tâches `asyncio.Semaphore(50)` avec cache LRU, puis batch-update DuckDB. Cap configurable `fcrdns_max_lookups_per_session` (default 5000).
- **[Acceptance criteria]** Test : ClaudeBot avec IP qui reverse vers `crawl.anthropic.com` + forward DNS valide → `bot_verified=True`. Test spoof : ClaudeBot UA avec IP random → `bot_spoofed=True`. Test cap : >5000 IPs distinctes → cap respecté + warning.
- **[Breaking changes]** Oui — la sémantique `bot_verified=False / bot_spoofed=False` change pour des bots Anthropic/Meta/etc. Migration : tâche T-B-14 re-ingest opt-in.
- **[Risques]** DNS lent/timeout → semaphore + timeout 3s par lookup + métrique `fcrdns_timeouts_total`.

### T-B-09
- **[Titre]** Hash URL 128-bit + validation UUID session_id
- **[Phase]** 0
- **[Effort]** 1 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/storage.py`, `backend/src/logs_analyzer/schema.py`, `backend/src/logs_analyzer/api/sessions.py`, `backend/src/logs_analyzer/api/_dependencies.py` (nouveau), `backend/tests/unit/test_storage_hash.py`, `backend/tests/integration/test_session_path_traversal.py`
- **[Dépendances]** T-B-01
- **[Description]** Remplacer `url_full_hash` 64-bit (UBIGINT) par `UUID` (HUGEINT 128-bit) ou `BLOB(16)` — DuckDB supporte UUID natif. Bénéfice : 0 collision avant 2^64 URLs. Côté API, dépendance FastAPI `valid_session_id(session_id: UUID)` qui rejette tout ce qui n'est pas un UUID v4 (path traversal `../../../etc/passwd` actuellement possible via `session_db_path`).
- **[Acceptance criteria]** Test : 10M URLs distinctes → 0 collision. Test : `GET /api/sessions/..%2F..%2Fetc%2Fpasswd` retourne 422. Tests path traversal exhaustifs.
- **[Breaking changes]** Oui — schéma DuckDB modifié (migration T-B-14).
- **[Risques]** UUID 16B vs UBIGINT 8B → +8B/hit × 100M = +800MB ; acceptable pour la sécurité collision.

### T-B-10
- **[Titre]** Ingestion async via Celery + table jobs + progression
- **[Phase]** 0
- **[Effort]** 4 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/tasks/celery_app.py` (nouveau), `backend/src/logs_analyzer/tasks/ingest_task.py` (nouveau), `backend/src/logs_analyzer/jobs.py` (nouveau), `backend/src/logs_analyzer/api/sessions.py`, `backend/src/logs_analyzer/api/jobs.py` (nouveau), `backend/src/logs_analyzer/metadata.py`, `docker-compose.yml`, `backend/pyproject.toml`, `backend/tests/integration/test_ingest_async.py`
- **[Dépendances]** T-B-05, T-B-06, T-B-08, T-B-09
- **[Description]** L'ingestion actuelle bloque le worker Uvicorn pendant N minutes sur 2GB. Bascule : (1) endpoint `POST /upload` écrit le tmpfile sur volume partagé, crée un `Job(id, session_id, kind=ingest, state=queued|running|done|failed, progress_pct, hits_processed, error)` en SQLite, pousse `ingest_task.delay(job_id)` Celery + Redis. (2) Worker Celery exécute le pipeline. (3) Endpoint `GET /api/jobs/{job_id}` + endpoint SSE `/api/jobs/{job_id}/stream` pour progress. (4) Worker met à jour `Job.progress_pct` toutes les 5000 hits.
- **[Acceptance criteria]** Upload 2GB ne bloque pas le serveur HTTP (test avec ping `/health` pendant ingestion). Job state transitions testées. SSE émet ≥1 event/sec. Échec parser → job.state=failed avec error tronqué 1KB.
- **[Breaking changes]** Oui — endpoint `POST /upload` retourne 202 + `{job_id}` au lieu de 200 + ingest_result. Frontend (T-F-XX) doit poller.
- **[Risques]** Celery + Redis ajoute 2 services à docker-compose → mitigation : `redis:7-alpine` + worker single, configuration claire.

### T-B-11
- **[Titre]** Rate limiting global + auth API key minimale (préparation Phase 4)
- **[Phase]** 0
- **[Effort]** 1.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/middleware/rate_limit.py` (nouveau), `backend/src/logs_analyzer/middleware/auth.py` (nouveau), `backend/src/logs_analyzer/main.py`, `backend/src/logs_analyzer/config.py`, `backend/tests/integration/test_rate_limit.py`
- **[Dépendances]** T-B-01
- **[Description]** Middleware `slowapi` ou implémentation maison Redis token bucket. Limite par IP : 60 req/min sur lecture, 5 upload/min, 1 enrich/min. Auth : header `X-API-Key` validé contre setting `LOGS_ANALYZER_API_KEYS` (liste). Mode dev sans clé pour faciliter audit-seo en local. T-B-39 (Phase 4) bascule vers DB.
- **[Acceptance criteria]** Test : 61e requête en 60s → 429 + header `Retry-After`. Test : header manquant en mode auth → 401. Test : audit-seo (origine localhost) sans clé en mode dev → 200.
- **[Breaking changes]** Oui (audit-seo doit envoyer X-API-Key) — derrière feature flag `auth_required` désactivé en Phase 0.
- **[Risques]** —

### T-B-12
- **[Titre]** Healthcheck enrichi + métriques basiques
- **[Phase]** 0
- **[Effort]** 1 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/api/health.py` (nouveau), `backend/src/logs_analyzer/main.py`, `backend/tests/integration/test_health.py`
- **[Dépendances]** T-B-07, T-B-10
- **[Description]** `/health` (liveness) reste minimal. Ajout `/health/ready` (readiness) qui vérifie : SQLite metadata writable, Redis ping OK, Celery worker visible (broker inspect), espace disque `data_dir` > 1GB libre, ip_ranges_age < 24h. Retourne 503 si KO. Ajout `/info` non-auth qui expose version + features flags.
- **[Acceptance criteria]** Test ready KO Redis down → 503. Test ready OK avec tous les checks → 200 + JSON détaillé.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-13
- **[Titre]** GitHub Actions CI : lint + typecheck + tests + coverage
- **[Phase]** 0
- **[Effort]** 1 j
- **[Fichiers touchés]** `.github/workflows/ci.yml`, `.github/workflows/release.yml`
- **[Dépendances]** T-B-02, T-B-04
- **[Description]** Workflow CI : matrix Python 3.12, install via uv, services Redis pour les tests intégration, run ruff, mypy, pytest avec cov, upload artifact JUnit + coverage. Workflow release : build image Docker multi-arch, push GHCR sur tag.
- **[Acceptance criteria]** Push branche `feat/*` déclenche CI ; PR voit les checks ; coverage ≥75% en Phase 0 (target 85% Phase 1).
- **[Breaking changes]** non
- **[Risques]** Limites runner GitHub free → mitigation : split jobs lint/test, cache uv venv.

### T-B-14
- **[Titre]** Système de migrations DuckDB versionné + migration 0001
- **[Phase]** 0
- **[Effort]** 2 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/migrations/__init__.py` (nouveau), `backend/src/logs_analyzer/migrations/0001_initial.py`, `backend/src/logs_analyzer/migrations/0002_url_hash_uuid_tz_aware.py`, `backend/src/logs_analyzer/migrations/runner.py`, `backend/src/logs_analyzer/storage.py`, `backend/tests/unit/test_migrations.py`
- **[Dépendances]** T-B-05, T-B-09
- **[Description]** Pas d'ORM lourd : runner maison qui maintient table `_schema_version` dans chaque DuckDB, applique les migrations en ordre. Migration 0001 = DDL actuel. Migration 0002 = url_full_hash UUID + ts tz-aware (re-ingest si nécessaire flag explicite). Idem pour SQLite metadata.
- **[Acceptance criteria]** Test : DB v0 → run migrations → v2. Test : DB v2 → run migrations → no-op. Test idempotence (run 2x).
- **[Breaking changes]** Oui — DBs existantes nécessitent migration explicite ; opérateur prévenu via release notes.
- **[Risques]** Migration de données massives (re-hash 100M rows) lent → CTAS DuckDB rapide, attendu < 30 min sur 100M.

### T-B-15
- **[Titre]** Audit trail SQLite : table `audit_log` toutes mutations
- **[Phase]** 0
- **[Effort]** 0.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/audit.py` (nouveau), `backend/src/logs_analyzer/api/sessions.py`, `backend/src/logs_analyzer/metadata.py`, `backend/tests/unit/test_audit.py`
- **[Dépendances]** T-B-01
- **[Description]** Table `audit_log(id, ts, actor, action, target_type, target_id, payload_json)`. Chaque POST/PUT/PATCH/DELETE émet un event. Préparation Phase 4 (multi-tenant).
- **[Acceptance criteria]** DELETE session → 1 ligne audit_log avec action='session.delete'.
- **[Breaking changes]** non
- **[Risques]** —

---

## Phase 1 — API complète + cohérence (20 j)

### T-B-16
- **[Titre]** Modèles Pydantic stricts pour 100% des endpoints (réponses)
- **[Phase]** 1
- **[Effort]** 3 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/schemas/__init__.py` (nouveau), `backend/src/logs_analyzer/schemas/sessions.py`, `backend/src/logs_analyzer/schemas/analytics.py`, `backend/src/logs_analyzer/schemas/jobs.py`, `backend/src/logs_analyzer/schemas/errors.py`, refonte `api/sessions.py`, `api/jobs.py`, `api/health.py`, `backend/tests/unit/test_schemas.py`
- **[Dépendances]** T-B-03, T-B-10
- **[Description]** Tous les endpoints actuels retournent `dict[str, Any]` → OpenAPI vide. Définir : `SessionRead`, `SessionListResponse`, `IngestJobRead`, `BotFamilyStatRead`, `TimelinePoint`, `WasteBreakdownRead`, `TopUrlRead`, `OrphanRead`, `StaleRead`, `TemplateBudgetRead`, `MobileFirstRead`, `TtfbRead`, `StatusCodeDistribution`, `FrequencyDistribution`, `ErrorResponse`. Tous typés Pydantic v2 avec exemples.
- **[Acceptance criteria]** `/openapi.json` expose un schéma complet, `openapi-typescript` génère un fichier sans `unknown`. Tests : chaque endpoint validé via `response_model` + valeur exemple matche le schéma.
- **[Breaking changes]** non (compatible structurellement)
- **[Risques]** Champs DuckDB en `Decimal`/`datetime` → sérialiseurs Pydantic dédiés.

### T-B-17
- **[Titre]** Préfixage `/api/v1` + alias compat `/api`
- **[Phase]** 1
- **[Effort]** 0.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/main.py`, tous les routers `api/*.py`, `backend/tests/integration/test_versioning.py`
- **[Dépendances]** T-B-16
- **[Description]** Préfixage uniforme `/api/v1`. Routes `/api/*` répondent en miroir avec header de dépréciation `Sunset` jusqu'à Phase 4.
- **[Acceptance criteria]** GET `/api/v1/sessions` 200 ; `/api/sessions` 200 + `Sunset` ; OpenAPI tag = "v1".
- **[Breaking changes]** Doux — frontend (T-F-XX) bascule sur v1.
- **[Risques]** —

### T-B-18
- **[Titre]** Pagination + tri standardisés (Page<T>) + filtres communs
- **[Phase]** 1
- **[Effort]** 2 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/api/_pagination.py` (nouveau), `backend/src/logs_analyzer/schemas/pagination.py`, refonte de tous les endpoints listants (`/sessions`, `/top-urls`, `/orphans`, `/stale`, `/by-template`, etc.), `backend/tests/integration/test_pagination.py`
- **[Dépendances]** T-B-16
- **[Description]** Réponse standard `Page[T]`: `{items: list[T], total: int, page: int, per_page: int, has_next: bool}`. Query params normalisés `?page=1&per_page=50&sort=hits:desc`. Whitelist de champs triables par endpoint (pas de `ORDER BY` sur input utilisateur direct).
- **[Acceptance criteria]** Tous les endpoints listants paginés, tests `?page=2&per_page=10`, test sort 422 sur champ non whitelisté.
- **[Breaking changes]** Oui — `top_urls` retournait un array, retourne désormais `Page`. Frontend bascule.
- **[Risques]** —

### T-B-19
- **[Titre]** ErrorResponse normalisé + handlers globaux
- **[Phase]** 1
- **[Effort]** 1 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/api/_errors.py` (nouveau), `backend/src/logs_analyzer/main.py`, `backend/tests/integration/test_error_responses.py`
- **[Dépendances]** T-B-16
- **[Description]** Schéma `ErrorResponse{code, message, detail, request_id, timestamp}`. Codes stables : `session_not_found`, `session_not_processed`, `validation_error`, `rate_limited`, `unauthorized`, `internal_error`. Handler global `RequestValidationError`, `HTTPException`, `Exception` qui rend ce schéma. `request_id` injecté par middleware.
- **[Acceptance criteria]** GET inexistant → JSON conforme. ValidationError → conforme. 500 → conforme + `request_id` loggé.
- **[Breaking changes]** Oui — message d'erreur change de structure.
- **[Risques]** —

### T-B-20
- **[Titre]** Logging structlog JSON + request_id middleware
- **[Phase]** 1
- **[Effort]** 1 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/middleware/request_id.py` (nouveau), `backend/src/logs_analyzer/main.py`, `backend/src/logs_analyzer/config.py`, `backend/tests/integration/test_logging.py`
- **[Dépendances]** T-B-19
- **[Description]** Configurer structlog en `JSONRenderer` en prod, `ConsoleRenderer` en dev (via `LOG_FORMAT`). Middleware ajoute `request_id` (UUID) en contextvar + header response `X-Request-Id`. Logs incluent automatiquement `request_id`, `path`, `method`, `status`, `duration_ms`.
- **[Acceptance criteria]** Test : un GET produit ≥1 ligne JSON valide avec request_id non vide. Header `X-Request-Id` présent.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-21
- **[Titre]** Métriques Prometheus `/metrics`
- **[Phase]** 1
- **[Effort]** 1.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/observability/metrics.py` (nouveau), `backend/src/logs_analyzer/main.py`, instrumentations dans `ingester.py`, `bot_verifier.py`, `tasks/ingest_task.py`, `backend/tests/integration/test_metrics.py`
- **[Dépendances]** T-B-20
- **[Description]** `prometheus-client`. Métriques : `http_requests_total{method,path,status}`, `http_request_duration_seconds`, `ingest_hits_processed_total{session_id}`, `ingest_duration_seconds`, `ingest_failures_total{kind}`, `bot_verify_total{family,verified,spoofed}`, `fcrdns_lookups_total`, `fcrdns_timeouts_total`, `ip_ranges_last_refresh_timestamp`, `duckdb_query_duration_seconds`, `celery_jobs_inflight`, `celery_jobs_total{state}`. Endpoint `/metrics` text/plain.
- **[Acceptance criteria]** GET `/metrics` retourne format Prometheus valide. Trafic test → counters incrémentent.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-22
- **[Titre]** Tracing OpenTelemetry (FastAPI + httpx + DuckDB spans)
- **[Phase]** 1
- **[Effort]** 1.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/observability/tracing.py` (nouveau), `backend/src/logs_analyzer/main.py`, `backend/src/logs_analyzer/storage.py`, `backend/pyproject.toml`
- **[Dépendances]** T-B-20
- **[Description]** Instrumenter FastAPI, httpx, sqlite3. DuckDB spans manuels (pas d'instrumentation officielle) wrap `query`/`query_dict`. Exporter OTLP vers `OTEL_EXPORTER_OTLP_ENDPOINT`. Sampling 100% en dev, parent-based en prod.
- **[Acceptance criteria]** Avec collector OTLP local (jaeger), une requête HTTP montre une trace avec spans HTTP + DuckDB.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-23
- **[Titre]** Endpoint `/sessions/{id}` patchable (label, site_url, timezone)
- **[Phase]** 1
- **[Effort]** 1 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/api/sessions.py`, `backend/src/logs_analyzer/schemas/sessions.py`, `backend/src/logs_analyzer/metadata.py`, `backend/tests/integration/test_session_patch.py`
- **[Dépendances]** T-B-16, T-B-15
- **[Description]** Aujourd'hui zéro PATCH. Permettre label/site_url/default_timezone/notes. Audit log automatique.
- **[Acceptance criteria]** PATCH passant ; champs absents préservés ; audit_log enregistre.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-24
- **[Titre]** Endpoint `GET /sessions/{id}/sample-hits` pour debug + UI
- **[Phase]** 1
- **[Effort]** 1 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/api/sessions.py`, `backend/src/logs_analyzer/aggregator.py`, `backend/src/logs_analyzer/schemas/analytics.py`, `backend/tests/integration/test_sample_hits.py`
- **[Dépendances]** T-B-16, T-B-18
- **[Description]** `?bot_family=&status_min=&status_max=&url_glob=&limit=100`. Échantillon de hits bruts. Utile pour vérifier le parsing (équivalent "preview" Botify) et alimenter T-F-XX (page d'inspection).
- **[Acceptance criteria]** Test filtres combinés ; résultat plafonné à 1000 même si `limit` >.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-25
- **[Titre]** Validation stricte des bornes (limit, per_page, dates) + paramètres communs
- **[Phase]** 1
- **[Effort]** 0.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/api/_validators.py` (nouveau), tous les routers
- **[Dépendances]** T-B-16
- **[Description]** Bornes : `limit ≤ 1000`, `per_page ≤ 200`, `min_days ∈ [1, 365]`, dates ISO 8601 strictes. `bot_family` validé contre Literal des familles.
- **[Acceptance criteria]** Tests 422 sur dépassements et entrées invalides.
- **[Breaking changes]** Doux — entrées invalides actuellement acceptées sont désormais rejetées.
- **[Risques]** —

### T-B-26
- **[Titre]** Doc OpenAPI : descriptions, exemples, tags, sécurité
- **[Phase]** 1
- **[Effort]** 1 j
- **[Fichiers touchés]** tous les routers, `backend/src/logs_analyzer/main.py`
- **[Dépendances]** T-B-16, T-B-19
- **[Description]** `summary`, `description`, `responses` typés, `examples` Pydantic, sécurité `APIKeyHeader` documentée. Important pour generation client TS frontend (T-F-XX).
- **[Acceptance criteria]** Validation `openapi-spec-validator` ; rendu Swagger UI complet.
- **[Breaking changes]** non
- **[Risques]** —

---

## Phase 2 — Features SEO marché à parité (28.5 j)

### T-B-27
- **[Titre]** Module sitemap : parser sitemap.xml + sitemap-index récursif + robots.txt
- **[Phase]** 2
- **[Effort]** 2.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/services/sitemap_service.py` (nouveau), `backend/src/logs_analyzer/services/robots_parser.py`, `backend/tests/unit/test_sitemap_service.py`
- **[Dépendances]** T-B-01
- **[Description]** Parser robots.txt → extraire `Sitemap:` directives. Récupérer chaque sitemap en parallèle (httpx async, semaphore 10), gérer sitemap-index, gzip, ≤50MB par sitemap. Output : `list[SitemapUrl(loc, lastmod, changefreq, priority)]`.
- **[Acceptance criteria]** Tests : sitemap simple, sitemap-index récursif (3 niveaux), gzip, malformé → erreur structurée.
- **[Breaking changes]** non
- **[Risques]** Sites avec >1M URLs sitemap → streaming XML (lxml `iterparse`).

### T-B-28
- **[Titre]** Croisement sitemap × logs : table `sitemap_urls` + endpoint `/sitemap-coverage`
- **[Phase]** 2
- **[Effort]** 2 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/migrations/0003_sitemap_urls.py`, `backend/src/logs_analyzer/api/sessions.py`, `backend/src/logs_analyzer/aggregator.py`, `backend/src/logs_analyzer/schemas/analytics.py`, `backend/tests/integration/test_sitemap_coverage.py`
- **[Dépendances]** T-B-27
- **[Description]** Migration : table `sitemap_urls(url_path UUID, url_query, lastmod, changefreq, priority, source_sitemap)`. Endpoint `POST /api/v1/sessions/{id}/sitemap` (URL ou upload XML), endpoint `GET /sitemap-coverage` retourne 4 buckets : `in_sitemap_crawled`, `in_sitemap_not_crawled`, `crawled_not_in_sitemap` (= orphans confirmés), `error_status_in_sitemap`.
- **[Acceptance criteria]** Test : sitemap 100 URLs, logs 80 dont 20 hors sitemap → coverage 80% ; 20 not_crawled ; 20 orphans.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-29
- **[Titre]** Filtres URL regex/glob/section sur tous les endpoints analytics
- **[Phase]** 2
- **[Effort]** 2 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/api/_filters.py` (nouveau), `backend/src/logs_analyzer/aggregator.py`, tous les endpoints analytics, `backend/tests/integration/test_url_filters.py`
- **[Dépendances]** T-B-18, T-B-25
- **[Description]** Query params communs `?url_glob=/blog/*` (LIKE escapé), `?url_regex=^/produit/(?!cat-).*` (DuckDB `regexp_matches`), `?section=blog,produit` (préfixe path). Validation regex compilable côté serveur (timeout protection via `re.compile` + warmup test). Préparation DSL T-B-46.
- **[Acceptance criteria]** Test combiné : `url_glob` + `bot_family` ; test regex invalide → 422 ; test injection SQL → escape OK.
- **[Breaking changes]** non
- **[Risques]** ReDoS → reject patterns avec backtracking quadratique (heuristique : longueur + nesting depth).

### T-B-30
- **[Titre]** Comparaison de périodes (`?compare_to=`)
- **[Phase]** 2
- **[Effort]** 3 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/api/sessions.py`, `backend/src/logs_analyzer/aggregator.py`, `backend/src/logs_analyzer/schemas/analytics.py`, `backend/tests/integration/test_period_compare.py`
- **[Dépendances]** T-B-29
- **[Description]** Tous les endpoints analytics acceptent `?from=2026-04-01&to=2026-04-15&compare_to=2026-03-15:2026-03-31`. Réponse enrichie `{current: {...}, previous: {...}, delta_pct: {...}}`. DuckDB excelle (1 query avec UNION + WINDOW).
- **[Acceptance criteria]** Test : delta hits Googlebot semaine vs semaine. Test période chevauchante → 422.
- **[Breaking changes]** Doux — opt-in via param.
- **[Risques]** —

### T-B-31
- **[Titre]** Time-to-discover (TTD) : `/sessions/{id}/discovery`
- **[Phase]** 2
- **[Effort]** 1.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/aggregator.py`, `backend/src/logs_analyzer/api/sessions.py`, `backend/src/logs_analyzer/schemas/analytics.py`, `backend/tests/unit/aggregator/test_discovery.py`
- **[Dépendances]** T-B-28
- **[Description]** Pour chaque URL nouvellement vue : `first_hit_ts - sitemap.lastmod` (ou `first_hit - earliest_window_ts`). Distribution en buckets (<1j, 1-3j, 3-7j, 7-30j, >30j). KPI : médiane TTD par template.
- **[Acceptance criteria]** Test : 3 URLs avec TTD 1j/5j/40j → bonnes buckets et médiane.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-32
- **[Titre]** Status codes timeline (par jour, par bot)
- **[Phase]** 2
- **[Effort]** 1 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/aggregator.py`, `backend/src/logs_analyzer/api/sessions.py`, `backend/src/logs_analyzer/schemas/analytics.py`, `backend/tests/unit/aggregator/test_status_timeline.py`
- **[Dépendances]** T-B-29, T-B-30
- **[Description]** Endpoint `/status-codes/timeline` : pivot date × code (200, 301, 404, 5xx). Granularité jour/heure (`?bucket=day|hour`).
- **[Acceptance criteria]** Test : pic 5xx un jour → série visible. Granularité hour testée.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-33
- **[Titre]** Export CSV / Excel / Parquet sur tous les endpoints listants
- **[Phase]** 2
- **[Effort]** 2 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/api/_export.py` (nouveau), tous les endpoints listants, `backend/pyproject.toml`, `backend/tests/integration/test_export.py`
- **[Dépendances]** T-B-18
- **[Description]** Header `Accept: text/csv` ou query `?format=csv|xlsx|parquet`. Streaming response pour gros volumes. DuckDB `COPY ... TO 'output.parquet'` natif. xlsx via `openpyxl` ou écriture native via DuckDB extension.
- **[Acceptance criteria]** Test : `top-urls?format=csv&limit=10000` retourne content-type correct + parse OK. Parquet > 100k lignes ne consomme pas plus de 200MB RAM (streaming).
- **[Breaking changes]** non
- **[Risques]** Excel limité 1M lignes → renvoyer 422 si dépassement.

### T-B-34
- **[Titre]** Ingestion delta : append + dédup par hash de ligne
- **[Phase]** 2
- **[Effort]** 3 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/storage.py`, `backend/src/logs_analyzer/ingester.py`, `backend/src/logs_analyzer/migrations/0004_hit_dedup_hash.py`, `backend/src/logs_analyzer/schema.py`, `backend/tests/integration/test_ingest_delta.py`
- **[Dépendances]** T-B-10, T-B-14
- **[Description]** Aujourd'hui chaque upload écrit dans la même DB sans dédup → ré-uploader le même fichier doublonne tout. Ajout colonne `hit_signature UUID` (hash de `ts || client_ip || method || url_path || url_query || status`). Index unique optionnel (mode "strict") ou anti-join à l'insert (mode "safe"). Endpoint `POST /upload` accepte `?mode=replace|append|dedup`.
- **[Acceptance criteria]** Test : upload même fichier 2x avec mode=dedup → total_hits inchangé. Mode replace → DROP + INSERT.
- **[Breaking changes]** Oui — schema migration.
- **[Risques]** Hash collision : SHA-256 tronqué 128 bits → P(collision) négligeable.

### T-B-35
- **[Titre]** Cron / scheduling natif (Celery beat) — schedules par session
- **[Phase]** 2
- **[Effort]** 2.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/migrations_meta/0001_schedules.py` (SQLite), `backend/src/logs_analyzer/api/schedules.py` (nouveau), `backend/src/logs_analyzer/tasks/scheduler_task.py` (nouveau), `backend/src/logs_analyzer/tasks/celery_app.py`, `backend/tests/integration/test_schedules.py`
- **[Dépendances]** T-B-10, T-B-34
- **[Description]** Table SQLite `session_schedules(id, session_id, cron, source_kind=s3|sftp|http, source_config_json, enabled, last_run_at, next_run_at)`. Beat tick toutes les 60s, déclenche un `ingest_remote_task`. Phase 2 stocke seulement la définition + manuel ; backend remote (S3/SFTP) en T-B-58.
- **[Acceptance criteria]** Schedule créé, `next_run_at` calculé via croniter. Test cron invalide → 422.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-36
- **[Titre]** Suivi délais (last-modified) sitemap → alerte URLs jamais crawlées
- **[Phase]** 2
- **[Effort]** 1.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/aggregator.py`, `backend/src/logs_analyzer/api/sessions.py`, `backend/src/logs_analyzer/schemas/analytics.py`, `backend/tests/unit/aggregator/test_sitemap_lag.py`
- **[Dépendances]** T-B-28, T-B-31
- **[Description]** URLs avec `lastmod` récent mais 0 hit Googlebot → endpoint `/sitemap-lag`. Tri par `(now - lastmod) DESC`.
- **[Acceptance criteria]** Test : 5 URLs nouvelles dans sitemap, 2 crawlées → 3 reportées avec lag.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-37
- **[Titre]** SQL editor sandbox (read-only DuckDB par session)
- **[Phase]** 2
- **[Effort]** 2.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/api/sql_console.py` (nouveau), `backend/src/logs_analyzer/services/sql_sandbox.py` (nouveau), `backend/tests/integration/test_sql_console.py`
- **[Dépendances]** T-B-11, T-B-21
- **[Description]** POST `/sessions/{id}/sql` body `{query: str, max_rows: int}`. Validation : (1) parse via `sqlglot` → AST = SELECT only, (2) exclure fonctions dangereuses (`COPY`, `INSTALL`, `LOAD`, `read_csv` sur path absolu...), (3) timeout 30s + max 10000 rows + `LIMIT` injecté si absent. Connexion DuckDB read-only. Comptabilité métriques temps + erreurs.
- **[Acceptance criteria]** Test : `SELECT 1` OK ; `DROP TABLE` 403 ; `SELECT * FROM read_csv('/etc/passwd')` 403 ; query > 30s timeout.
- **[Breaking changes]** non
- **[Risques]** Échappées SQL → tests de pénétration sur sqlglot ; setting `sql_console_enabled` par défaut OFF en prod.

### T-B-38
- **[Titre]** Vues sauvegardées (`session_views`) — filtres + sort + nom
- **[Phase]** 2
- **[Effort]** 1.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/migrations_meta/0002_session_views.py`, `backend/src/logs_analyzer/api/views.py` (nouveau), `backend/tests/integration/test_views.py`
- **[Dépendances]** T-B-29, T-B-15
- **[Description]** Table `session_views(id, session_id, name, endpoint, params_json, created_by, created_at)`. CRUD complet. Frontend (T-F-XX) consomme.
- **[Acceptance criteria]** CRUD testé ; lien view → endpoint reproductible.
- **[Breaking changes]** non
- **[Risques]** —

---

## Phase 3 — Différenciation IA + Insights (22.5 j)

### T-B-39
- **[Titre]** Endpoint `/ai-bots/coverage` (parc URLs visitées par les IA bots)
- **[Phase]** 3
- **[Effort]** 1.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/api/ai_bots.py` (nouveau), `backend/src/logs_analyzer/aggregator_ai.py` (nouveau), `backend/src/logs_analyzer/schemas/ai_bots.py`, `backend/tests/unit/aggregator/test_ai_coverage.py`
- **[Dépendances]** T-B-16, T-B-29
- **[Description]** Pour chaque famille IA (gptbot, claudebot, perplexitybot, ccbot, applebot_extended, google_extended, meta_externalagent, bytespider, mistralai, etc.) : nombre URLs distinctes vues, ratio vs Googlebot, top 10 templates, dernier hit. Comparaison "couverture IA vs SEO".
- **[Acceptance criteria]** Test 12 familles ; matrice produit cohérente.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-40
- **[Titre]** Endpoint `/ai-bots/compliance` — respect robots.txt par les IA
- **[Phase]** 3
- **[Effort]** 2 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/services/robots_parser.py`, `backend/src/logs_analyzer/aggregator_ai.py`, `backend/src/logs_analyzer/api/ai_bots.py`, `backend/tests/unit/aggregator/test_ai_compliance.py`
- **[Dépendances]** T-B-27, T-B-39
- **[Description]** Parser robots.txt pour les directives `User-agent: GPTBot/ClaudeBot/...`. Si `Disallow: /private/` mais bot vu sur `/private/*` → violation. Output : `{bot, total_hits, violations, sample_violation_urls}`. Différenciateur fort vs Botify.
- **[Acceptance criteria]** Test : robots.txt avec `User-agent: GPTBot\nDisallow: /admin/` + log GPTBot sur `/admin/foo` → 1 violation. Test bot non listé → fallback wildcard `*`.
- **[Breaking changes]** non
- **[Risques]** Robots.txt complexe (combinaisons User-agent/Allow/Disallow) → utiliser `urllib.robotparser` étendu.

### T-B-41
- **[Titre]** Endpoint `/ai-bots/timeline` (jour × famille IA)
- **[Phase]** 3
- **[Effort]** 1 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/aggregator_ai.py`, `backend/src/logs_analyzer/api/ai_bots.py`, `backend/tests/unit/aggregator/test_ai_timeline.py`
- **[Dépendances]** T-B-39, T-B-32
- **[Description]** Série temporelle pivot date × ai_family. Permet à T-F-XX d'afficher la montée en charge IA.
- **[Acceptance criteria]** Test : 30 jours × 5 familles → matrice 30×5.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-42
- **[Titre]** Endpoint `/ai-bots/spoof-radar` — détection avancée
- **[Phase]** 3
- **[Effort]** 2.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/aggregator_ai.py`, `backend/src/logs_analyzer/api/ai_bots.py`, `backend/src/logs_analyzer/services/spoof_detector.py` (nouveau), `backend/tests/unit/services/test_spoof_detector.py`
- **[Dépendances]** T-B-08, T-B-39
- **[Description]** Combinaison signaux : (1) UA bot connu + IP hors range/FCrDNS échec, (2) UA Googlebot/Bingbot mais ASN inconnu (via lookup `team-cymru` ou MaxMind GeoLite2 ASN gratuit, optionnel), (3) volume anormal sur ASN datacenter, (4) répétition séquentielle même IP UA différents. Liste les Top spoofers avec score 0-100.
- **[Acceptance criteria]** Tests : faux Googlebot depuis IP DigitalOcean → score >80. Vrai Googlebot vérifié → exclu.
- **[Breaking changes]** non
- **[Risques]** MaxMind nécessite licence pour ASN ; fallback sans = score basé sur (1)+(4) seulement.

### T-B-43
- **[Titre]** Engine d'insights automatiques (anomalies)
- **[Phase]** 3
- **[Effort]** 4 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/insights/__init__.py` (nouveau), `backend/src/logs_analyzer/insights/engine.py`, `backend/src/logs_analyzer/insights/patterns/`, `backend/src/logs_analyzer/migrations/0005_insights.py`, `backend/src/logs_analyzer/api/insights.py` (nouveau), `backend/tests/unit/insights/`
- **[Dépendances]** T-B-30, T-B-32, T-B-40
- **[Description]** Patterns : (a) `crawl_drop` (Googlebot -50% J/J-7), (b) `5xx_spike` (>1% sur >1h), (c) `orphan_burst` (URLs orphelines crawlées en hausse), (d) `ai_bot_new_arrival` (nouvelle famille apparaît), (e) `template_imbalance` (1 template > 60% du budget), (f) `static_waste` (>30% hits sur static). Stockage `insights(id, session_id, pattern, severity, evidence_json, created_at)`. Endpoint `GET /sessions/{id}/insights`.
- **[Acceptance criteria]** Tests par pattern (positive + negative), stockage idempotent.
- **[Breaking changes]** non
- **[Risques]** Sensibilité seuils → tous configurables via settings ; documenter.

### T-B-44
- **[Titre]** Annotations timeline (release markers)
- **[Phase]** 3
- **[Effort]** 1 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/migrations_meta/0003_annotations.py`, `backend/src/logs_analyzer/api/annotations.py` (nouveau), `backend/tests/integration/test_annotations.py`
- **[Dépendances]** T-B-15
- **[Description]** Table SQLite `annotations(id, session_id, ts, kind=release|migration|incident|note, label, description)`. CRUD. Endpoints analytics retournent annotations dans la fenêtre via param `?include_annotations=true`.
- **[Acceptance criteria]** Annotation visible sur timeline `?include_annotations=true`.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-45
- **[Titre]** DSL filtres composables (JSON tree → SQL fragment)
- **[Phase]** 3
- **[Effort]** 3 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/services/filter_dsl.py` (nouveau), `backend/src/logs_analyzer/schemas/filter_dsl.py`, refonte `_filters.py` pour consommer DSL, `backend/tests/unit/services/test_filter_dsl.py`
- **[Dépendances]** T-B-29
- **[Description]** Schéma JSON arbre `{op: AND|OR|NOT, children: [...] | {field, op: eq|in|between|like|regex, value}}`. Champs whitelistés. Render en SQL parametré (jamais de concat). Permet à T-F-XX de construire un query builder visuel complexe.
- **[Acceptance criteria]** Tests : `(bot=googlebot AND status>=400) OR (url ~ "^/private")` → SQL params correct ; injection bloquée ; expression invalide 422.
- **[Breaking changes]** non
- **[Risques]** Complexité expressions imbriquées → cap profondeur (default 8).

### T-B-46
- **[Titre]** Endpoint diff entre deux périodes par template / URL
- **[Phase]** 3
- **[Effort]** 2 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/aggregator.py`, `backend/src/logs_analyzer/api/sessions.py`, `backend/src/logs_analyzer/schemas/analytics.py`, `backend/tests/integration/test_diff.py`
- **[Dépendances]** T-B-30
- **[Description]** Endpoint `/diff?template=&dimension=hits|status_5xx|avg_ttfb&from_a=&to_a=&from_b=&to_b=`. Top URLs ayant le plus changé. Use case : post-déploiement.
- **[Acceptance criteria]** Test : page A 100 hits → 50 hits (-50%) listée en top diff.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-47
- **[Titre]** Heatmap horaire (jour × heure) par bot
- **[Phase]** 3
- **[Effort]** 0.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/aggregator.py`, `backend/src/logs_analyzer/api/sessions.py`, `backend/tests/unit/aggregator/test_heatmap.py`
- **[Dépendances]** T-B-16
- **[Description]** Pivot DOW × hour, `bot_family` filter. Frontend (T-F-XX) consomme pour heatmap.
- **[Acceptance criteria]** Test : 24×7 cellules. Lundi 14h hot.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-48
- **[Titre]** Détection patterns paramètres (faceted nav, session-id)
- **[Phase]** 3
- **[Effort]** 1.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/aggregator.py`, `backend/src/logs_analyzer/api/sessions.py`, `backend/tests/unit/aggregator/test_param_patterns.py`
- **[Dépendances]** T-B-29
- **[Description]** Décompose `url_query` en clés, regroupe par fingerprint de clés (`?color&size`). Top patterns gaspilleurs (volume × low-conv-signal). Détecte session id via entropie élevée des valeurs.
- **[Acceptance criteria]** Test : 1000 hits avec `?session=abc...` distincts détectés comme session-like.
- **[Breaking changes]** non
- **[Risques]** —

---

## Phase 4 — Productisation OSS (32 j)

### T-B-49
- **[Titre]** Multi-tenancy : modèle `Project` + `User` + `ApiKey` SQLite
- **[Phase]** 4
- **[Effort]** 3 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/migrations_meta/0004_tenancy.py`, `backend/src/logs_analyzer/models/`, `backend/src/logs_analyzer/services/projects.py`, `backend/src/logs_analyzer/api/projects.py`, refonte `metadata.py` pour ajouter `project_id` sur sessions, `backend/tests/integration/test_tenancy.py`
- **[Dépendances]** T-B-15, T-B-23
- **[Description]** Tables `users(id, email, role)`, `projects(id, slug, name, owner_id)`, `api_keys(id, hashed_key, project_id, scopes, expires_at)`. `sessions.project_id` FK CASCADE. Toutes les queries scoping par project_id.
- **[Acceptance criteria]** Test : sessions de project A invisibles avec API key project B (404).
- **[Breaking changes]** Oui — sessions existantes assignées au "default" project lors de la migration.
- **[Risques]** —

### T-B-50
- **[Titre]** Auth : JWT (frontend) + API key (intégrations) + RBAC
- **[Phase]** 4
- **[Effort]** 3 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/middleware/auth.py`, `backend/src/logs_analyzer/api/auth.py` (nouveau), `backend/src/logs_analyzer/services/auth_service.py`, `backend/tests/integration/test_auth.py`
- **[Dépendances]** T-B-49, T-B-11
- **[Description]** Endpoints `/auth/login`, `/auth/refresh`. JWT HS256/EdDSA. Roles : `viewer`, `editor`, `admin`. Décorateur `@require_scope("session:write")` côté router. API keys hashées (Argon2). Mode "single user" par défaut pour OSS self-host simple.
- **[Acceptance criteria]** Test login → JWT, JWT expiré 401, viewer ne peut DELETE 403.
- **[Breaking changes]** Oui — auth devient obligatoire (sauf mode single-user). Frontend (T-F-XX) bascule.
- **[Risques]** —

### T-B-51 — DONE (livré différemment de la spec initiale)
- **[Titre]** Connecteur GSC + croisement clicks/impressions
- **[Phase]** 4
- **[Effort réel]** ~2 j (la majorité existait déjà en Phase E, T-B-51 = fermeture)
- **[Fichiers réels]** `backend/src/logs_analyzer/services/google_credentials.py`, `backend/src/logs_analyzer/services/gsc_sync.py`, `backend/src/logs_analyzer/services/gsc_import.py`, `backend/src/logs_analyzer/aggregator_gsc.py`, `backend/src/logs_analyzer/api/gsc.py`, `backend/src/logs_analyzer/migrations/_0008_gsc.py`, `backend/tests/integration/test_gsc_api.py`
- **[Dépendances]** T-B-49 ✓
- **[Description]** Service Account (et non OAuth audit-seo) — choix pragmatique pour OSS self-host : un seul fichier JSON monté en read-only, pas de redirect/callback à héberger, pas de stockage Fernet à entretenir. `POST /sessions/{id}/gsc/sync` (au lieu de `/projects/{slug}/...`) pull `searchanalytics.query` sur dimensions `page` + `query` séparément, écrit dans `gsc_pages(import_id, page_url, clicks, impressions, ctr, position, url_full_hash)` et `gsc_queries` (au lieu de `gsc_url_metrics` — même contenu, schéma plus riche aligné sur l'import CSV). Le scoping session-level matche le design DuckDB-per-session. Endpoint résumé `GET /sessions/{id}/gsc/seo-impact` retourne `{bot_urls, urls_with_clicks, wasted_crawl_urls, wasted_crawl_ratio, total_clicks, total_impressions}` en un appel ; les détails par URL passent par `/pages-no-clicks`, `/pages-no-crawl`, `/high-pr-low-impressions`, `/overlap`, `/top-queries`.
- **[Acceptance criteria]** ✓ couvert : `aggregator_gsc.pages_crawled_no_clicks` + `/pages-no-clicks` listent les URLs avec hits Googlebot mais 0 clic ; `seo_impact_summary` agrège le total wasted. Test : `test_seo_impact_summary` + `test_pages_no_clicks_endpoint`.
- **[Breaking changes]** non
- **[Risques]** Quotas GSC → pagination 25k/page jusqu'à cap 100k (`gsc_sync.MAX_ROWS_PER_DIMENSION`), pas de cache 24h pour l'instant (à ajouter si on observe le throttling en prod).

### T-B-52
- **[Titre]** Webhooks Slack / Teams / generic HTTP sur events
- **[Phase]** 4
- **[Effort]** 2 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/services/webhooks.py`, `backend/src/logs_analyzer/migrations_meta/0005_webhooks.py`, `backend/src/logs_analyzer/api/webhooks.py`, `backend/tests/integration/test_webhooks.py`
- **[Dépendances]** T-B-43, T-B-49
- **[Description]** Table `webhooks(id, project_id, kind, url, secret, events_json, enabled)`. Events : `ingest.completed`, `insight.created`, `alert.fired`. Signature HMAC-SHA256 sur le body. Retry exponentiel via Celery (3 tries, 1m/5m/30m).
- **[Acceptance criteria]** Test : insight créé → POST sur webhook mock + signature valide.
- **[Breaking changes]** non
- **[Risques]** SSRF (webhook URL = localhost) → blocklist plages privées.

### T-B-53
- **[Titre]** Alerting : table `alerts` + Celery beat eval périodique
- **[Phase]** 4
- **[Effort]** 2.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/migrations_meta/0006_alerts.py`, `backend/src/logs_analyzer/services/alerting.py`, `backend/src/logs_analyzer/tasks/alert_eval_task.py`, `backend/src/logs_analyzer/api/alerts.py`, `backend/tests/integration/test_alerting.py`
- **[Dépendances]** T-B-43, T-B-52
- **[Description]** `alerts(id, project_id, name, query_dsl, threshold_op, threshold_value, frequency_minutes, channel_webhook_id, last_eval_at, last_state)`. Celery beat tick 5min. État machine `ok|firing|resolved`. Appui sur DSL T-B-45.
- **[Acceptance criteria]** Test : alert "5xx > 1%" se déclenche, push webhook, repasse OK quand metric retombe.
- **[Breaking changes]** non
- **[Risques]** Évaluation lente sur 1000 alerts → pool bornée + métriques.

### T-B-54
- **[Titre]** Multi-domaines : 1 session = N hosts groupés
- **[Phase]** 4
- **[Effort]** 2 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/migrations/0007_multi_host.py`, `backend/src/logs_analyzer/parsers/apache_combined.py`, `backend/src/logs_analyzer/parsers/json_lines.py`, `backend/src/logs_analyzer/aggregator.py`, `backend/tests/integration/test_multi_host.py`
- **[Dépendances]** T-B-14, T-B-29
- **[Description]** Ajout colonne `host VARCHAR` dans `log_hits`. Parser Apache extrait `vhost` quand présent. Tous les endpoints filter `?host=`.
- **[Acceptance criteria]** Test : logs concaténant 2 vhosts → endpoints filtrent par host.
- **[Breaking changes]** Oui — schema.
- **[Risques]** —

### T-B-55
- **[Titre]** Bot verifier service stateful : LRU + métriques + endpoint debug
- **[Phase]** 4
- **[Effort]** 1.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/bot_verifier.py`, `backend/src/logs_analyzer/services/bot_service.py` (nouveau), `backend/src/logs_analyzer/api/debug.py`, `backend/tests/unit/test_bot_service.py`
- **[Dépendances]** T-B-07, T-B-08, T-B-21
- **[Description]** Promouvoir `BotVerifier` en service singleton avec LRU `lru_cache(maxsize=100k)` sur `(ua, ip) → result`, métriques hit/miss, endpoint `GET /api/v1/debug/verify?ua=...&ip=...` (admin only) pour QA. Refresh hooké à T-B-07.
- **[Acceptance criteria]** Test : 1M verify → cache hit ratio observable. Endpoint debug retourne classification + verified.
- **[Breaking changes]** non
- **[Risques]** —

### T-B-56
- **[Titre]** Schéma DuckDB compactable + retention + Parquet froid
- **[Phase]** 4
- **[Effort]** 3 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/services/storage_lifecycle.py`, `backend/src/logs_analyzer/tasks/lifecycle_task.py`, `backend/src/logs_analyzer/storage.py`, `backend/tests/integration/test_storage_lifecycle.py`
- **[Dépendances]** T-B-14, T-B-34
- **[Description]** Tâche Celery beat quotidienne : (1) `VACUUM ANALYZE` DuckDB par session, (2) export hits > 90j en `cold/{session_id}/{yyyy-mm}.parquet`, supprime ces lignes de la DB hot, (3) DuckDB lit Parquet via `read_parquet` à la volée pour les queries historiques. Setting `retention_hot_days`, `retention_cold_days`.
- **[Acceptance criteria]** Test : 100 hits anciens → migrés en parquet, query toujours visible. Disk usage hot DB diminue.
- **[Breaking changes]** non (transparent)
- **[Risques]** Latence Parquet > DuckDB hot → bench, accepté pour froid.

### T-B-57
- **[Titre]** Ingestion S3 / GCS / Azure Blob (boto3 / fsspec)
- **[Phase]** 4
- **[Effort]** 2.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/connectors/s3.py`, `backend/src/logs_analyzer/tasks/ingest_remote_task.py`, `backend/src/logs_analyzer/services/source_registry.py`, `backend/src/logs_analyzer/migrations_meta/0007_log_sources.py`, `backend/tests/integration/test_ingest_s3.py`
- **[Dépendances]** T-B-34, T-B-35
- **[Description]** Table `log_sources(id, project_id, kind=s3|gcs|az|sftp|http|cloudflare_logpush, config_encrypted_json)`. Worker remote download → cache local → ingest. Cloudflare Logpush spec (timestamps, fields, dedup). Encryption Fernet sur secrets.
- **[Acceptance criteria]** Test : upload fichier moto S3 → ingest pull + insert.
- **[Breaking changes]** non
- **[Risques]** Bande passante worker → métrique + cap.

### T-B-58
- **[Titre]** Ingestion SFTP + scheduling cron complet
- **[Phase]** 4
- **[Effort]** 1.5 j
- **[Fichiers touchés]** `backend/src/logs_analyzer/connectors/sftp.py`, `backend/src/logs_analyzer/tasks/ingest_remote_task.py`, `backend/tests/integration/test_ingest_sftp.py`
- **[Dépendances]** T-B-57
- **[Description]** Lib `paramiko` ou `asyncssh`. Auth clé/password chiffrée. Pattern path `/var/log/nginx/*-{date}.log.gz`. Cursor par filename pour ingestion delta.
- **[Acceptance criteria]** Test SFTP container fixture : 3 fichiers → ingest.
- **[Breaking changes]** non
- **[Risques]** Clés SSH leak → chiffrement obligatoire + audit_log à chaque connexion.

### T-B-59
- **[Titre]** Dockerfile multi-stage prod + image distroless slim + healthcheck
- **[Phase]** 4
- **[Effort]** 1 j
- **[Fichiers touchés]** `backend/Dockerfile`, `backend/Dockerfile.dev`, `docker-compose.yml`, `docker-compose.dev.yml`
- **[Dépendances]** T-B-12
- **[Description]** Multi-stage `builder` (uv install → wheel) + `runtime` (python:3.12-slim, non-root user, no `--reload`, gunicorn+uvicorn workers, HEALTHCHECK CMD curl /health/ready). Image runtime <200MB. Worker Celery image dérivée. dev-compose garde --reload, prod-compose lance gunicorn 4w.
- **[Acceptance criteria]** Build prod < 200MB ; run avec `docker run --read-only` (sauf /tmp et /app/data) OK ; HEALTHCHECK passe.
- **[Breaking changes]** Oui (image change radicalement). Documentation release notes.
- **[Risques]** —

### T-B-60
- **[Titre]** Doc OSS : README, ARCHITECTURE.md, CONTRIBUTING.md, LICENSE AGPL-3.0
- **[Phase]** 4
- **[Effort]** 2 j
- **[Fichiers touchés]** `README.md`, `ARCHITECTURE.md`, `CONTRIBUTING.md`, `LICENSE`, `docs/getting-started.md`, `docs/comparison.md`
- **[Dépendances]** T-B-49 → T-B-59
- **[Description]** README pro avec demo gif, comparison Botify/OnCrawl/JetOctopus/SF LFA/SEOlyzer, install Docker one-liner, getting-started 10 min. ARCHITECTURE.md : modules + diagrammes Mermaid. AGPL-3.0 license + COPYING.
- **[Acceptance criteria]** PR review interne ; lint markdown clean ; comparison checklist alignée avec T-M-XX.
- **[Breaking changes]** non
- **[Risques]** —

---

## Dépendances inter-domaines

**Backend → Frontend (T-F-XX)** :
- T-B-10 (job + SSE) — exige T-F-XX qui poll/écoute le job state pour upload progress
- T-B-16/T-B-18/T-B-19 — frontend doit re-générer son client TS via `openapi-typescript`
- T-B-30 (compare_to) — UI compare deux périodes
- T-B-37 (SQL editor) — UI éditeur Monaco
- T-B-38 (saved views) — UI gestion des vues
- T-B-43 (insights) — UI insights cards (similaire audit-seo)
- T-B-50 (auth JWT) — frontend login + storage token
- T-B-39/40/41/42 (AI bots) — refonte page IA-first

**Backend → Marché (T-M-XX)** :
- T-B-51 (GSC) dépend de la décision marché de partager OAuth client ID avec audit-seo (T-M-XX)
- T-B-60 (doc OSS) dépend du positionnement marché final + comparatif (T-M-XX)
- T-B-49 (multi-tenancy) dépend du modèle commercial choisi (self-host single vs cloud multi)

**Marché → Backend** :
- Choix licence AGPL-3.0 vs Apache impacte T-B-60 et toutes les dépendances Python (vérification compat — paramiko OK MIT, sqlglot MIT, prometheus_client Apache 2.0)

**Frontend → Backend** :
- T-F-XX query builder visuel exige T-B-45 (DSL) **avant** la spec UI
- T-F-XX export buttons dépendent de T-B-33

---

## Roadmap critique path (Phase 0 + 1, ordre exécutable)

Séquence minimale pour avoir un outil **utilisable en prod interne** (sans Phase 2/3/4) — **48.5 j**.

```
T-B-01 → T-B-02 → T-B-04 → T-B-13         (foundations test/lint/CI : 5 j)
       ↘ T-B-03                            (typage propre : 2 j, parallèle)

T-B-05 → T-B-06 → T-B-09                   (parsers fix : 2.5 j)
T-B-07 → T-B-08                            (IP ranges + FCrDNS : 4 j, parallèle après 01)
T-B-14                                      (migrations : 2 j, après 05/09)

T-B-10                                      (Celery async : 4 j, après 05/06/08/09)
T-B-11 → T-B-12                             (rate limit + health : 2.5 j, parallèle)
T-B-15                                      (audit log : 0.5 j)

→ Phase 1 :
T-B-16 → T-B-17 → T-B-18 → T-B-19          (Pydantic + v1 + pagination + errors : 6.5 j)
       ↘ T-B-20 → T-B-21 → T-B-22          (logging + metrics + tracing : 4 j, parallèle)
T-B-23 → T-B-24 → T-B-25 → T-B-26          (PATCH + samples + bornes + doc : 3.5 j)
```

Sur le critical path strict (sans parallélisation) : T-B-01 → T-B-04 → T-B-05 → T-B-06 → T-B-09 → T-B-14 → T-B-10 → T-B-16 → T-B-17 → T-B-18 → T-B-19 = **22.5 j**.

Avec 1 dev en plein temps + parallélisation raisonnable : **Phases 0 + 1 livrables en 6 à 7 semaines**. Phase 2 ajoute 4 semaines, Phase 3 trois semaines, Phase 4 cinq semaines. **Total ~18-20 semaines** pour atteindre le best-in-class spécifié.

---

## Notes critiques de l'agent backend

1. **L'ordre T-B-05 → T-B-08 → T-B-09 → T-B-14 → T-B-10 est non négociable** : on ne peut pas migrer le schema en parallèle d'un changement de pipeline d'ingestion sans risquer des DBs corrompues. Si l'opérateur veut accélérer, on peut fusionner T-B-09 dans la migration 0002 (T-B-14) au prix d'une PR plus volumineuse.

2. **T-B-43 (insights engine) doit explicitement réutiliser le pattern `audit-seo/insights/`** déjà éprouvé (chantier 34) : même protocol `Pattern`, même `InsightDraft` Pydantic, même tri severity × impact. Pas de réinvention.

3. **T-B-49 + T-B-50 (multi-tenancy + auth) sont la frontière OSS** : avant cette phase, l'outil reste single-user et les breaking changes sont tolérés. Après, on freeze l'API publique. À planifier soigneusement avec T-M-XX (positionnement).

4. **Le DuckDB par session est une force, pas une faiblesse** : pas de PostgreSQL central, isolation parfaite, GDPR-friendly (DELETE session = unlink fichier). Garder ce design même en multi-tenant — `project_id` reste métadonnée SQLite, jamais embarqué dans les DuckDB.

5. **Risque coverage absolue** : objectif 85% est réaliste sur les modules métier (parsers, aggregators, services), mais l'API plumbing tombera vite à ~70%. C'est OK — pondérer le seuil par module dans `pyproject.toml`.
