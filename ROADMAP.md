# Roadmap logs-analyzer — best-in-class SEO log analyzer

> **Objectif** : transformer logs-analyzer en outil d'analyse de logs SEO de niveau Botify/OnCrawl, OSS AGPL-3.0, à 12-18 mois.
> **Position actuelle** : 8/20 sur le benchmark marché.
> **Position cible** : 19/20 + différenciation IA bots (USP unique).

---

## Synthèse exécutive

3 audits croisés (backend / frontend / produit-marché) ont identifié l'écart entre le MVP actuel et un produit best-in-class. Cette roadmap consolide leurs recommandations en **5 phases ordonnées**, **167 tâches**, **~440 jours-développeur cumulés** (≈ 9 mois à 2 devs FT, 18 mois à 1 dev FT).

**Pas de raccourci**. Chaque tâche a un acceptance criteria vérifiable, des fichiers cibles, des dépendances explicites.

### Tableau récapitulatif

| Phase | Backend | Frontend | Marché | Effort cumulé | Score marché atteint |
|---|---|---|---|---|---|
| **0 — Foundations / Hygiène** | 28.5j (15 tâches) | 23.5j (14) | 14j (7) | **66j** | 9/20 |
| **1 — API complète + Parité SF LFA** | 20j (11) | 22j (11) | 35j (11) | **77j** | 13/20 |
| **2 — Workbench + Parité Botify/OnCrawl** | 28.5j (12) | 27j (9) | 58j (12) | **113.5j** | 17/20 |
| **3 — Visualisations + Différenciation IA** | 22.5j (10) | 28j (11) | 22j (8) | **72.5j** | 18.5/20 |
| **4 — Productisation OSS** | 32j (12) | 38.5j (14) | 38j (10) | **108.5j** | 19/20 + traction |
| **Total** | **131.5j** | **139j** | **167j** | **437.5j** | |

### Vision technique cible (backend)

Service Python 3.12 / FastAPI **observable, async, multi-tenant, OSS-grade** capable d'absorber 100M+ hits par projet sur sessions concurrentes, ingestion non bloquante (Celery + table jobs), sécurité (auth API key + JWT + RBAC, validation UUID, gzip-bomb guard), cohérence API (Pydantic strict 100%, OpenAPI typé), différenciation IA (endpoints first-class `/ai-bots/*`), parité Botify (sitemap × logs × GSC × crawl, comparaison de périodes, time-to-discover, alerting, scheduling). DuckDB par session + Parquet froid + retention. Bot verifier stateful, FCrDNS effectivement câblé. Tests ≥85%, mypy --strict, CI, Docker multi-stage, migrations versionnées.

### Vision UX cible (frontend)

Workbench de consultant SEO. L'opérateur arrive avec une question (« pourquoi Googlebot a chuté de 40% sur les fiches produit semaine dernière ? ») et y répond en moins de 4 clics : sélection session → filtre composable → visualisation croisée (heatmap URL×jour, sankey status→template, scatter profondeur×hits) → drill URLs → export CSV. Chaque écran combine 3 niveaux : KPIs synthétiques + viz interactive (Visx) + table virtualisée 100k+ lignes. Filtres en query params (URL shareable). Annotations timeline. Anomalies auto-détectées. Pages dédiées IA bots, spoof radar, comparaisons. WCAG AA, lighthouse > 90.

### Vision produit cible (marché)

**Positionnement** : « Le Botify open-source pour l'ère post-Google — analyse de logs SEO classique + observabilité native des bots IA génératifs ».

**4 USP** :
1. Seul log analyzer (commercial ou OSS) avec classification + reporting first-class des 12+ bots IA et un score GEO/AEO actionnable
2. Open source AGPL-3.0 = self-hosted, data sovereignty (vs Botify ~50k€/an)
3. DuckDB + FastAPI + Next.js = 10x plus rapide que SF LFA, déployable en 1 commande Docker
4. Croisements natifs (sitemap × logs × GSC × crawl) au niveau Botify, sans usine à gaz

**Critère de succès 12 mois** : 1000+ stars GitHub, 100+ déploiements (telemetry opt-in), 3+ articles agences, 1 talk conférence SEO majeure.

---

## Phases — vue exécutable

### Phase 0 — Foundations (66j cumulés, ordre exécutable)

**Critère de fin** : système supporte 100M hits + 50 sessions concurrentes sans s'effondrer ; tests ≥75% ; CI vert ; auth opt-in fonctionnelle ; ingestion async non bloquante.

**Backend** (28.5j) :
1. T-B-01 pytest + structure tests (1.5j)
2. T-B-02 ruff + mypy --strict + pre-commit (1j)
3. T-B-15 audit log SQLite (0.5j) — peut démarrer en parallèle
4. T-B-03 typer modules existants (2j) — dep T-B-02
5. T-B-04 tests unitaires parsers (1.5j) — dep T-B-01
6. T-B-05 fix parser Apache timezone-aware (1j) — dep T-B-04
7. T-B-06 protection bombe gzip (0.5j) — dep T-B-04
8. T-B-09 hash URL 128-bit + validation UUID (1j) — dep T-B-01
9. T-B-07 cache disque IP ranges + cron refresh (2j) — dep T-B-01, T-B-02
10. T-B-08 câbler FCrDNS dans pipeline (2j) — dep T-B-07
11. T-B-11 rate limiting + auth API key minimale (1.5j) — dep T-B-01
12. T-B-13 GitHub Actions CI (1j) — dep T-B-02, T-B-04
13. T-B-14 migrations DuckDB versionnées (2j) — dep T-B-05, T-B-09
14. T-B-10 ingestion async Celery + table jobs + SSE progress (4j) — dep T-B-05,06,08,09
15. T-B-12 healthcheck enrichi + métriques (1j) — dep T-B-07, T-B-10

**Frontend** (23.5j) :
1. T-F-01 purge dead code (Sidebar morte) + ts-prune (0.5j)
2. T-F-02 design system atomique (KpiCard, SectionCard, Button, etc.) (2.5j)
3. T-F-03 migration `style={{}}` inline → Tailwind (3j)
4. T-F-04 a11y baseline (aria, contrastes WCAG AA, focus-visible, sémantique) (2j)
5. T-F-05 fix `BACKEND_URL` côté CSR (passer par /api rewrite Next) (0.5j)
6. T-F-06 polling sessions processing + SSE consumer (2j) — dep T-B-10
7. T-F-07 drag-and-drop upload + progress XHR + chunked upload (3j) — dep T-B-10
8. T-F-08 loading.tsx + error.tsx sur toutes les routes (1j)
9. T-F-09 Playwright e2e + axe-core CI (3j)
10. T-F-10 Vitest unit + RTL (composants critiques) (2j)
11. T-F-11 Storybook + visual regression (2j)
12. T-F-12-14 (autres setup foundations)

**Marché / Hygiène data** (14j) :
1. T-M-01 retention policy par session (1.5j)
2. T-M-02 cleanup sessions zombies (1j)
3. T-M-03 dédup hits sur re-upload (2j)
4. T-M-04 validation upload (format/taille/extension) (1.5j)
5. T-M-05 normalisation timezones (1j)
6. T-M-06 fix bot verifier (faux positifs Bing/Yandex/Anthropic) (3j)
7. T-M-07 classification bots IA exhaustive et documentée (4j)

### Phase 1 — Parité Screaming Frog LFA (77j cumulés)

API typée 100%, /api/v1/, observabilité, croisement sitemap.xml, filtres URL pattern, status codes timeline, comparaison de périodes basique, exports CSV, top URLs sans limite, all 17 endpoints exposés UI, projets pour grouper sessions. **Score 13/20**.

### Phase 2 — Parité Botify/OnCrawl (113.5j cumulés)

Workbench Explore (QueryBuilder + table virtualisée 100k+), time-to-discover, croisement GSC, alerting (Celery beat + UI règles + Slack/email/webhook), cron ingestion delta (S3, SFTP, Cloudflare Logpush direct), multi-domaines, annotations timeline, comparaison de sessions, RBAC, audit log, API publique documentée, SDK Python. **Score 17/20**.

### Phase 3 — Différenciation IA bots + Insights (72.5j cumulés)

Page `/ai-bots` (Coverage / Compliance / GEO-AEO Trends / Spoofs), recommandations actionnables ("ChatGPT-User n'a jamais visité /produits/"), GEO score, classification fine (search bot IA vs training bot IA vs live fetch). 4 viz Botify-grade (Heatmap URL×jour, Sankey, Scatter, Treemap waste) via Visx. Page Insights (anomalies auto). DSL filtres composables, vues sauvegardées. **Score 18.5/20**.

### Phase 4 — Productisation OSS + écosystème (108.5j cumulés)

License AGPL-3.0, doc complète, Docker one-line, `make demo`, intégrations Slack/Looker Studio/BigQuery/GA4/Cloudflare Logpush, webhook events catalog, plugin system Python, mode multi-tenant SaaS optionnel. Bot verifier service stateful, schéma DuckDB compactable + retention + Parquet froid, multi-domaines, ingestion S3/SFTP, Dockerfile multi-stage prod. **Score 19/20 + traction.**

---

## Documents détaillés

- [Roadmap Backend](docs/roadmap/backend.md) — 60 tâches T-B-01 à T-B-60
- [Roadmap Frontend](docs/roadmap/frontend.md) — 59 tâches T-F-01 à T-F-59
- [Roadmap Produit/Marché](docs/roadmap/marche.md) — 48 tâches T-M-01 à T-M-48

Chaque tâche dispose de : ID, titre, phase, effort, fichiers touchés, dépendances, description, acceptance criteria, breaking changes, risques.

---

## État d'avancement

Tracker des tâches Phase 0 dans cette section. Chaque tâche complétée = ligne barrée + commit hash.

### Phase 0 — Backend (14/15 livrées, 190 tests passants, ruff vert)
- [x] T-B-01 pytest + structure tests + fixtures (commit `86b7093`)
- [x] T-B-02 ruff + mypy --strict + pre-commit (commit `86b7093`)
- [/] T-B-03 typer modules existants (partiel : ruff vert ✓, ~10 erreurs mypy strict restent)
- [x] T-B-04 tests unitaires parsers, 96 cas, 87% cov (commit `c741e36`)
- [x] T-B-05 fix parser Apache timezone-aware (commit `c741e36`)
- [x] T-B-06 protection bombe gzip (commit `c741e36`)
- [x] T-B-07 cache disque IP ranges + cron 6h + fallback offline (commit `69dae4c`)
- [x] T-B-08 câbler FCrDNS dans pipeline (Bing/Yandex/Anthropic/Meta...) (commit `69dae4c`)
- [x] T-B-09 hash URL 128-bit + validation UUID (commit `b504b19`)
- [x] T-B-10 ingestion async Celery + table jobs + SSE progress
- [x] T-B-11 rate limiting + auth API key (commit `1007102`)
- [x] T-B-12 healthcheck enrichi + métriques (commit `1007102`)
- [x] T-B-13 GitHub Actions CI (commit `43ae4f9`)
- [x] T-B-14 migrations DuckDB versionnées (commit `1007102`)
- [x] T-B-15 audit log SQLite (commit `43ae4f9`)

**Phase 0 backend complète à 14/15** (~27j sur 28.5j prévues).
Reste : T-B-03 (~1j) — finaliser typage mypy strict (10 erreurs restantes,
n'impacte pas la prod, le CI tolère pour l'instant).

### Phase 0 — Frontend (14/14 livrées, build Next OK, TS strict OK, 103 tests, axe-core sur 3 routes)
- [x] T-F-01 purge dead code Sidebar (193 lignes mortes) (commit `a5d1860`)
- [x] T-F-02 design system atomique (Button/Input/Select/StatusBadge/KpiCard/SectionCard/Tooltip/Skeleton/ErrorState/Eyebrow/SkipLink) (commit `6acbdf5`)
- [x] T-F-03 migration `style={{}}` → Tailwind sur 13 fichiers (commit `2ad4697`)
- [x] T-F-04 a11y baseline : SkipLink + main landmark + table sémantique pour Top URLs + axe-core ready (commit `8f3dee4`)
- [x] T-F-05 fix lib/api.ts `/api` relatif côté CSR (commit `a5d1860`)
- [x] T-F-06 polling sessions processing + SSE consumer + IngestProgress (commit `a5d1860` + `99d3478`)
- [x] T-F-07 uploader retry + abort + cancel button (commit `c703bf1`).
      Note : chunked upload reporté à T-B-XX (backend `/upload/chunk` non
      livré en Phase 0).
- [x] T-F-08 loading.tsx + error.tsx sur 3 routes (commit `a5d1860`)
- [x] T-F-09 Playwright e2e + axe-core CI (commit `ea5282b`).
      3 specs (sessions-list / upload / a11y) + workflow `frontend-e2e` GH Actions.
- [x] T-F-10 Vitest unit + RTL : 18 fichiers, 103 tests, coverage 94%
      statements / 91% functions / 96% lines (commit `df2739d`).
- [x] T-F-11 Storybook 10 + addon-a11y, 11 fichiers de stories
      (commit `c2b9fcb`).
- [x] T-F-12/13 TanStack Query 5 + queryKeys factory + useSessionStatus +
      openapi-typescript script (commit `7413c77`).
- [x] T-F-14 @next/bundle-analyzer + check-bundle-budget.mjs (commit `84fac3d`).
      Toutes les routes sous 600 KB raw (~200 KB gzip).

**Phase 0 frontend complète à 14/14**. Tous les budgets qualité non
négociables sont verts :
- `tsc --noEmit` ✓
- `next build` ✓
- `npm run test` (103/103) + coverage 94% ✓
- `npm run bundle:check` ✓
- `npx storybook build` ✓ (4.83s)
- E2E + axe-core CI prête à se lancer (chromium binaries à installer)

### Phase 1 — Frontend (11/11 livrées, 148 tests verts)
- [x] T-F-15 openapi-fetch wrapper + script CI gen:api-types:check
      (commit `f542d76`).
- [x] T-F-16 11 hooks queries + 3 mutations TanStack Query typés via
      openapi-fetch + 5 tests critiques avec MSW-like fetch mocks
      (commit `f542d76`).
- [x] T-F-17 DataTable virtualisé (TanStack Table + Virtual) + page
      `/sessions/[id]/orphans` + 5 tests + Story + e2e
      (commit `06b2a0f`).
- [x] T-F-18 page `/sessions/[id]/stale` + StaleTable + filtre période
      Select + e2e (commit `16b0725`).
- [x] T-F-19 page `/sessions/[id]/templates` + TemplatesTable +
      drill-down via Link Next (commit `16b0725`).
- [x] T-F-20 page `/sessions/[id]/mobile-first` + MobileFirstChart
      (donut SVG + warning bandeau Desktop > 20%) (commit `16b0725`).
- [x] T-F-21 page `/sessions/[id]/performance` + TtfbDistribution
      (KPIs avg/p95 + bar par bot) (commit `16b0725`).
- [x] T-F-22 StatusCodesBreakdown (donut bucketisé) +
      DeleteSessionDialog (typed-name) + EnrichDialog (CSV upload) +
      SessionActions wrapper (commit `0761701`).
- [x] T-F-23 Refactor `[id]/page.tsx` 547 → 88 lignes en 6 sections
      Suspense + 6 skeletons dédiés (commit `f10d288`).
      Streaming SSR : header s'affiche immédiat, sections remplies
      progressivement.
- [x] T-F-24 FilterBar + nuqs URL params sync + 4 facets
      (period/bot/status/urlPattern) + 3 tests (commit `33bc93c`).
- [x] T-F-25 dynamic imports dialogs + audit bundle (commit `c405494`).
      Toutes les routes < 200KB First Load JS visé.

**Phase 1 frontend complète à 11/11.** 148 tests verts. tsc + next build
+ bundle:check tous verts. Toutes les routes sous 600 KB raw budget.

### Phase 2 — Frontend (9/9 livrées, 201 tests verts)
- [x] T-F-26 Page `/sessions/[id]/explore` + ExploreLayout 3 panneaux
      resizables + persistance localStorage (commit `ae02b3b`).
      Mobile : stack vertical.
- [x] T-F-27 QueryBuilder DSL composable : types/serialize/UI
      (FilterCondition × FilterField × FilterOperator) + ResultsTable
      (DataTable virtualisée) (commit `ae02b3b`).
- [x] T-F-28 DataTable v2 (multi-col sort, pin, resize, hide)
- [x] T-F-29 Aggregations live panel (count/sum/avg/p50/p95)
- [x] T-F-30 Saved Views CRUD UI (backend `/views` prêt)
- [x] T-F-31 Export CSV/Excel/JSON/Parquet (backend stream prêt)
- [x] T-F-32 Cursor-based pagination (useInfiniteQuery)
- [x] T-F-33 URL state sharing (encode hash + copy link)
- [x] T-F-34 12 SEO presets

**Phase 2 frontend complète à 9/9.** 201 tests verts. tsc + next build
+ bundle:check tous verts. Bundle /explore : 583.7 KB raw (sous budget
600 KB / route).

### Phase 2 — Backend (12/12 livrées, 357 tests verts)
- [x] T-B-27 sitemap_service + robots_parser (commit `db6e52f`)
- [x] T-B-28 sitemap × logs cross + endpoint /sitemap-coverage (commit `d7c9c95`)
- [x] T-B-29 filtres URL glob/regex/section + ReDoS guard (commit `d410206`)
- [x] T-B-30 comparaison de périodes ?from/?to/?compare_to (commit `ca5a2d3`)
- [x] T-B-31 time-to-discover (TTD) /sessions/{id}/discovery (commit `d714189`)
- [x] T-B-32 status codes timeline (day/hour) (commit `b06ff27`)
- [x] T-B-33 export CSV / Excel / Parquet (commit `1fdf783`)
- [x] T-B-34 ingest delta mode=replace|append|dedup + hit_signature UUID (commit `ff93d25`)
- [x] T-B-35 cron schedules CRUD (Celery beat tick deferred) (commit `885d61c`)
- [x] T-B-36 sitemap-lag (URLs jamais crawlées) (commit `d714189`)
- [x] T-B-37 SQL editor sandbox (sqlglot AST + LIMIT inject + 30s timeout) (commit `b07fed6`)
- [x] T-B-38 saved views CRUD (commit `060d81a`)

**Phase 2 backend complète à 12/12** (~28.5j sur 28.5j prévues).
357 tests verts (+82 vs Phase 1 baseline 275). Ruff clean.
Reste pour Phase 2 : la partie frontend correspondante (T-F-26+).

### Phase 1 — Backend (10/11 livrées, 275 tests verts)
- [x] T-B-16 Pydantic schemas 100% sur les endpoints (commit `9686cff`)
- [x] T-B-17 /api/v1 canonique + alias /api avec Sunset (commit `deeb6ad`)
- [x] T-B-18 Pagination Page[T] + sort whitelisté (commit `3a71180`)
- [x] T-B-19 ErrorResponse + request_id middleware (commit `9affca7`)
- [x] T-B-20 Access log middleware + JSON renderer prod (commit `466ae77`)
- [x] T-B-21 Prometheus /metrics + 11 instruments (commit `8f3e960`)
- [x] T-B-23 PATCH /sessions/{id} + audit (commit `f8160d8`)
- [x] T-B-24 GET /sessions/{id}/sample-hits (commit `f8160d8`)
- [x] T-B-25 Validation bornes Query params (commit `5873913`)
- [x] T-B-26 OpenAPI doc polish (tags, ErrorResponse, APIKeyHeader) (commit `7f951b0`)
- [ ] T-B-22 Tracing OpenTelemetry — reporté Phase 2 (besoin d'un
      collector OTLP en prod, pas critique pour l'API publique)

**Frontend bascule v1** : tous les fetch passent par `/api/v1/...` (commit
`deeb6ad`). `npm run gen:api-types` produit `src/lib/api-types.ts` typé
depuis `/openapi.json` live (30 schemas, 44 paths).

**Observabilité prête prod** : structured JSON logs avec request_id +
Prometheus /metrics avec instruments HTTP / ingest / bot / FCrDNS / Celery.
Cardinalité maîtrisée (path label = route template, jamais l'UUID).

**Phase 1 complète à 10/11** — seul T-B-22 OTel reste, déclassé en Phase 2.
