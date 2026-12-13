# Roadmap Frontend — Logs Analyzer Best-in-Class

**Cible** : `frontend/` (port 3990, Next.js 15 + React 19 + TS strict + Tailwind v4)
**Objectif** : workbench analytique de niveau Botify/OnCrawl, pas une refonte cosmétique

---

## Vision UX cible (10 lignes)

Le frontend doit devenir un **workbench de consultant SEO** où chaque page est une station d'analyse, pas un dashboard décoratif. L'opérateur arrive avec une question (« pourquoi Googlebot a chuté de 40% sur les fiches produit semaine dernière ? ») et doit pouvoir y répondre en moins de 4 clics : sélection session → filtre composable (bot=Googlebot, template=PDP, période=14j) → visualisation croisée (heatmap URL×jour, sankey status→template, scatter profondeur×hits) → drill jusqu'à la liste d'URLs concernées → export CSV. Chaque écran combine **3 niveaux** : KPIs synthétiques (cards), visualisation interactive (Visx, hover/zoom/brush), table virtualisée (100k+ lignes). Tout est filtrable, tout est exportable, tout est partageable par URL (filtres en query params). La timeline porte des annotations (releases, migrations). Les anomalies se découvrent automatiquement (page Insights). La compliance IA bots a sa propre page. Les comparaisons avant/après sont natives. A11y WCAG AA non négociable, lighthouse > 90, FCP < 1.5s sur la page Explore avec 50k lignes virtualisées.

---

## Tableau récapitulatif

| Phase | Nb tâches | Effort total (j-dev) | Dép. backend bloquantes |
|---|---|---|---|
| Phase 0 — Foundations | 14 | 23.5j | T-B-01 (OpenAPI typé), T-B-02 (DELETE session), T-B-03 (status polling) |
| Phase 1 — Couverture API + tooling | 11 | 22j | T-B-01..T-B-10 (10 endpoints manquants typés) |
| Phase 2 — Workbench analytique | 9 | 27j | T-B-11 (saved views CRUD), T-B-12 (cursor pagination), T-B-13 (export CSV stream) |
| Phase 3 — Visualisations Botify-grade | 11 | 28j | T-B-14 (heatmap agg), T-B-15 (sankey agg), T-B-16 (treemap), T-B-17 (annotations) |
| Phase 4 — Pages dédiées + Insights | 14 | 38.5j | T-B-18..T-B-25 (insights, alerts, compare, ai-bots, spoof, sql-explorer, integrations, projects) |
| **Total** | **59** | **139j** | |

---

## Phase 0 — Foundations (23.5j)

```
[ID] T-F-01
[Titre] Inventaire & purge dead code (Sidebar dupliqué, exports morts)
[Phase] 0
[Effort] 0.5j
[Fichiers touchés]
  - SUPPRIMER frontend/src/components/Sidebar.tsx (193 lignes mortes)
  - frontend/src/components/GlobalSidebar.tsx (audit imports)
  - frontend/src/app/layout.tsx (vérifier imports)
[Dépendances] —
[Description] Supprimer Sidebar.tsx (composant mort dupliqué avec GlobalSidebar). Auditer chaque export du dossier components/ pour traquer les autres morts. Ajouter `ts-prune` en devDep + script `pnpm dead-code` qui sort en CI si > 0 export inutilisé.
[Acceptance criteria]
  - `npx ts-prune` retourne 0 export non utilisé hors entry points
  - Build Next.js OK, aucun import cassé
  - `git grep -n "Sidebar"` ne trouve plus de référence à l'ancien composant
[Breaking changes] non
[Risques] aucun (suppression de code non utilisé). Mitigation : grep complet avant rm.
```

```
[ID] T-F-02
[Titre] Système de design atomique (KpiCard, SectionCard, StatusBadge, Button, Input, Select)
[Phase] 0
[Effort] 2.5j
[Fichiers touchés]
  - frontend/src/components/ui/KpiCard.tsx (nouveau)
  - frontend/src/components/ui/SectionCard.tsx (nouveau)
  - frontend/src/components/ui/StatusBadge.tsx (nouveau)
  - frontend/src/components/ui/Button.tsx (nouveau)
  - frontend/src/components/ui/Input.tsx (nouveau)
  - frontend/src/components/ui/Select.tsx (nouveau)
  - frontend/src/components/ui/Tooltip.tsx (nouveau, basé sur Radix)
  - frontend/src/components/ui/index.ts
  - frontend/tailwind.config.ts (palette tokens : bg-canvas, bg-surface, text-primary, text-muted, border-subtle, accent, danger, warn, success)
  - frontend/src/app/globals.css (CSS variables couleurs WCAG AA)
[Dépendances] T-F-01
[Description] Construire le socle de design system avec tokens Tailwind + 7 composants atomiques. Tous typés strict, tous testés. Variants via cva (class-variance-authority). Couleurs choisies pour respecter WCAG AA (text-muted = #94A3B8 sur #0B1220 = ratio 4.51:1, plus 3.8:1 actuel). Adopter Radix UI primitives pour Tooltip, Dialog, DropdownMenu (a11y native).
[Acceptance criteria]
  - 0 prop `style={{...}}` dans ces composants, 100% Tailwind
  - Tests Vitest sur chaque composant (variants, a11y role, click handlers)
  - Storybook story par composant (si Storybook adopté T-F-13)
  - axe-core sur chaque story = 0 violation
  - Contraste mesuré via outil dev = ≥ 4.5:1 sur tout texte body
[Breaking changes] non (composants nouveaux, pas encore utilisés)
[Risques] sur-engineering du design system. Mitigation : limiter strictement aux 7 composants listés, pas de variantes spéculatives.
```

```
[ID] T-F-03
[Titre] Migration `style={{}}` inline → Tailwind utilities sur les 11 fichiers existants
[Phase] 0
[Effort] 3j
[Fichiers touchés]
  - frontend/src/app/page.tsx
  - frontend/src/app/sessions/page.tsx
  - frontend/src/app/sessions/[id]/page.tsx (sera de toute façon split T-F-23)
  - frontend/src/app/upload/page.tsx
  - frontend/src/components/GlobalSidebar.tsx
  - frontend/src/components/PendingShell.tsx
  - frontend/src/components/TimelineChart.tsx
  - tous les autres composants existants
[Dépendances] T-F-02
[Description] Remplacer chaque `style={{...}}` par classes Tailwind via tokens du design system. Adopter convention claudeMd. Refactor incremental, 1 fichier par commit. Aucun regression visuelle (screenshots Playwright avant/après).
[Acceptance criteria]
  - `git grep "style={{" frontend/src/` retourne 0 (sauf cas exceptionnels documentés type SVG dynamique)
  - Screenshots Playwright pixel-diff < 2% sur les 3 pages existantes
  - Bundle size ne régresse pas (mesure via `next build` analyze)
[Breaking changes] non
[Risques] regressions visuelles. Mitigation : Playwright visual regression sur chaque fichier migré.
```

```
[ID] T-F-04
[Titre] Fix `BACKEND_URL` côté CSR — adopter rewrite Next.js `/api/*` → backend
[Phase] 0
[Effort] 1j
[Fichiers touchés]
  - frontend/next.config.ts (ajouter `rewrites()`)
  - frontend/src/lib/api.ts (refonte : tout passe par `/api/...`, plus de `BACKEND_URL` exposé)
  - frontend/.env.local.example
  - frontend/src/lib/api.test.ts (nouveau)
[Dépendances] —
[Description] Le bug actuel : `lib/api.ts` lit `process.env.BACKEND_URL` qui est undefined côté browser donc fetch échoue silencieusement en CSR. Solution : configurer `next.config.ts` rewrites pour proxifier `/api/*` → `${BACKEND_URL}/*`. Côté browser, on appelle toujours `/api/sessions/...` (relatif). Côté SSR, idem (même URL). Plus aucun env var côté browser, plus de NEXT_PUBLIC_ nécessaire. Sécurise aussi la prod (pas d'URL backend exposée).
[Acceptance criteria]
  - `lib/api.ts` ne référence plus aucune env var
  - Test Playwright : appel CSR depuis page sessions → fetch OK
  - Test Playwright : appel CSR avec backend down → erreur explicite gérée par error.tsx
  - `next dev` + `next start` fonctionnent identiquement
[Breaking changes] oui (URL pattern change). Communiquer via CHANGELOG si lib externe consomme.
[Risques] CORS si rewrite mal configuré. Mitigation : test Playwright avec backend réel.
```

```
[ID] T-F-05
[Titre] Ajouter `loading.tsx` et `error.tsx` sur toutes les routes app/
[Phase] 0
[Effort] 1j
[Fichiers touchés]
  - frontend/src/app/loading.tsx (nouveau, root)
  - frontend/src/app/error.tsx (nouveau, root)
  - frontend/src/app/sessions/loading.tsx (nouveau)
  - frontend/src/app/sessions/[id]/loading.tsx (nouveau)
  - frontend/src/app/sessions/[id]/error.tsx (nouveau)
  - frontend/src/app/upload/loading.tsx (nouveau)
  - frontend/src/components/ui/Skeleton.tsx (nouveau)
  - frontend/src/components/ui/ErrorState.tsx (nouveau, avec retry button + message + Sentry tag)
[Dépendances] T-F-02
[Description] Chaque route doit avoir un loading.tsx (skeleton réaliste, pas spinner générique) et un error.tsx (avec bouton retry, message clair, fallback graceful). Skeleton imite la structure réelle de la page (cards de KPI grisées, table avec rows fantômes).
[Acceptance criteria]
  - Test Playwright : navigation lente (throttle CPU) → skeleton visible avant contenu
  - Test Playwright : backend KO → error.tsx s'affiche avec bouton retry fonctionnel
  - axe-core sur skeleton et error = 0 violation
  - Aucun "flash of empty content" sur navigation
[Breaking changes] non
[Risques] skeleton trop générique. Mitigation : 1 skeleton par layout réel, mesure avec Lighthouse CLS.
```

```
[ID] T-F-06
[Titre] Polling sessions PROCESSING via TanStack Query (refetchInterval)
[Phase] 0
[Effort] 1.5j
[Fichiers touchés]
  - frontend/package.json (ajouter @tanstack/react-query)
  - frontend/src/app/providers.tsx (nouveau, QueryClientProvider)
  - frontend/src/app/layout.tsx (wrap providers)
  - frontend/src/components/PendingShell.tsx (refonte avec useQuery)
  - frontend/src/hooks/useSessionStatus.ts (nouveau)
  - frontend/src/hooks/useSessionStatus.test.ts (nouveau)
[Dépendances] T-B-03 (endpoint GET /sessions/{id}/status retourne PROCESSING/READY/FAILED + progress %)
[Description] PendingShell actuellement statique (l'utilisateur F5). Brancher TanStack Query avec `refetchInterval: data => data.status === 'PROCESSING' ? 3000 : false`. Afficher progress bar si backend retourne %, sinon spinner + ETA approximatif basé sur taille fichier. Toast de notification quand passe à READY. Auto-redirect vers `/sessions/[id]` après 1.5s sur READY.
[Acceptance criteria]
  - Test Playwright : upload mock → page pending → polling toutes les 3s → bascule auto en READY
  - Aucun memory leak (cleanup interval au unmount, vérifié via React DevTools profiler)
  - Throttle réseau slow-3G : polling continue, pas de stack d'appels en attente
[Breaking changes] non
[Risques] DDoS du backend si polling agressif. Mitigation : refetchInterval=3s min, exponential backoff sur erreur (3s → 6s → 12s plafonné).
```

```
[ID] T-F-07
[Titre] Upload : drag-and-drop + XHR.upload.onprogress + retry/resume
[Phase] 0
[Effort] 2.5j
[Fichiers touchés]
  - frontend/src/app/upload/page.tsx (refonte complète)
  - frontend/src/components/upload/DropZone.tsx (nouveau)
  - frontend/src/components/upload/UploadProgress.tsx (nouveau)
  - frontend/src/lib/uploader.ts (nouveau, abstraction XHR/fetch avec progress)
  - frontend/src/lib/uploader.test.ts (nouveau, MSW pour mocker)
  - frontend/e2e/upload.spec.ts (nouveau)
[Dépendances] T-B-04 (endpoint POST /sessions/{id}/files supporte multipart resumable, idéalement TUS protocol ou chunked)
[Description] Drag-and-drop avec react-dropzone (ou implémentation native si bundle critique). XHR au lieu de fetch pour avoir `upload.onprogress` (fetch streams ne supporte pas progress upload côté browser). Affichage : barre de progress avec %, vitesse Mo/s, ETA, taille uploadée/totale. Bouton cancel (xhr.abort()). Si backend supporte chunks (T-B-04 idéalement TUS), implémenter resume après échec réseau. Validation côté client : extension .log/.gz, taille max 2GB.
[Acceptance criteria]
  - Test Playwright : drop fichier 100MB → progress bar avance de 0 à 100%, vitesse affichée
  - Test Playwright : cancel mid-upload → requête abort, état reset
  - Test Playwright : drop fichier .pdf → erreur de validation avant upload
  - a11y : drop zone focusable au clavier, aria-label, fallback `<input type=file>` accessible
[Breaking changes] non
[Risques] memory leak XHR si plusieurs uploads. Mitigation : cleanup ref XHR au unmount, tests fuite via Playwright + perf monitor.
```

```
[ID] T-F-08
[Titre] A11y baseline : aria-label, focus-visible, skip-to-content, sémantique tables/headings
[Phase] 0
[Effort] 1.5j
[Fichiers touchés]
  - frontend/src/app/layout.tsx (ajouter SkipLink)
  - frontend/src/components/SkipLink.tsx (nouveau)
  - frontend/src/components/GlobalSidebar.tsx (aria-label sur tous les boutons-icônes, role=navigation)
  - frontend/src/app/globals.css (`:focus-visible` global avec ring 2px primary)
  - frontend/src/app/sessions/page.tsx (table : `<table>` + `<thead>` + scope, caption sr-only)
  - frontend/src/app/sessions/[id]/page.tsx (idem)
[Dépendances] T-F-02, T-F-03
[Description] Audit a11y complet et fix : tous les boutons-icônes ont aria-label, hiérarchie h1→h2→h3 sans saut, focus-visible visible (pas outline:none), skip-to-content au début du body. Tables HTML sémantiques (pas div role=table). Sidebar avec role=navigation. Landmarks (`<main>`, `<aside>`, `<header>`).
[Acceptance criteria]
  - axe-core 0 violation sur les 3 pages existantes (test CI)
  - Lighthouse a11y score ≥ 95 sur les 3 pages
  - Test Playwright : navigation au clavier (Tab/Shift+Tab) traverse toute la page sans piège, focus visible à chaque étape
  - Test Playwright : skip-to-content fonctionne (Tab depuis URL bar → Enter → focus sur main)
[Breaking changes] non
[Risques] aucun
```

```
[ID] T-F-09
[Titre] Setup Playwright e2e + axe-core + visual regression
[Phase] 0
[Effort] 1.5j
[Fichiers touchés]
  - frontend/playwright.config.ts (nouveau)
  - frontend/e2e/fixtures.ts (nouveau, server start, seed DB)
  - frontend/e2e/sessions-list.spec.ts (nouveau)
  - frontend/e2e/session-detail.spec.ts (nouveau)
  - frontend/e2e/upload.spec.ts (nouveau)
  - frontend/e2e/a11y.spec.ts (nouveau, axe-core sur chaque route)
  - frontend/package.json (ajouter @playwright/test, @axe-core/playwright)
  - frontend/.github/workflows/frontend-ci.yml (nouveau)
[Dépendances] T-F-04
[Description] Pipeline e2e complète : démarre backend FastAPI mocké (ou réel avec seed), démarre Next.js, exécute les specs Playwright. Visual regression via Playwright `toHaveScreenshot()`. axe-core injection sur chaque page testée (0 violation = critère bloquant CI).
[Acceptance criteria]
  - `pnpm test:e2e` passe en local et en CI
  - 3 specs minimum couvrent les 3 pages existantes (smoke + filtres + a11y)
  - Screenshots stockés dans e2e/__screenshots__/, diff < 0.5%
  - CI fail si axe-core trouve violation niveau ≥ moderate
[Breaking changes] non
[Risques] flaky tests sur CI. Mitigation : retries 2, timeouts généreux, beforeEach attend bien hydration.
```

```
[ID] T-F-10
[Titre] CI Lighthouse + bundle budget
[Phase] 0
[Effort] 1j
[Fichiers touchés]
  - frontend/.github/workflows/frontend-ci.yml (ajouter job lighthouse)
  - frontend/lighthouserc.json (nouveau, budgets)
  - frontend/package.json (ajouter @lhci/cli, next-bundle-analyzer)
  - frontend/next.config.ts (intégrer bundle analyzer flag)
[Dépendances] T-F-09
[Description] Lighthouse CI sur chaque PR. Budgets : performance ≥ 85, a11y ≥ 95, best-practices ≥ 90, SEO ≥ 90. First Load JS < 200KB par route. Bundle analyzer en commande dédiée. Slack/PR comment avec scores.
[Acceptance criteria]
  - PR CI échoue si lighthouse perf < 85 ou a11y < 95
  - `pnpm analyze` génère report HTML
  - Dashboard interne (ou simple commit comment) trace évolution scores
[Breaking changes] non
[Risques] flaky lighthouse en CI. Mitigation : médiane sur 3 runs, throttle constant.
```

```
[ID] T-F-11
[Titre] Migration globale : viewer SSR séquentiel → composants client avec TanStack Query
[Phase] 0
[Effort] 2j
[Fichiers touchés]
  - frontend/src/app/sessions/page.tsx (server component → liste, client pour filtres)
  - frontend/src/app/sessions/[id]/page.tsx (split, voir T-F-23)
  - frontend/src/lib/queryKeys.ts (nouveau, factory clés)
  - frontend/src/hooks/useSession.ts (nouveau)
  - frontend/src/hooks/useSessionStats.ts (nouveau)
  - frontend/src/hooks/useTopUrls.ts (nouveau, avec params filtrables)
[Dépendances] T-F-06
[Description] Sortir de l'anti-pattern force-dynamic + 7 fetch SSR séquentiels. Adopter pattern : server component squelette + client components avec TanStack Query (avec hydration via dehydratedState). Cache 60s par défaut, invalidation manuelle via queryClient.invalidateQueries.
[Acceptance criteria]
  - Page détail FCP < 1.5s (vs ~3s actuel mesuré sur dataset réaliste)
  - Aucun `force-dynamic` sauf justification documentée
  - Test : navigation interne entre 2 sessions ne refetch pas si data en cache
[Breaking changes] non
[Risques] hydration mismatch. Mitigation : tests Playwright check `console.error` count = 0.
```

```
[ID] T-F-12
[Titre] Header global avec breadcrumb + recherche commande (cmd+k)
[Phase] 0
[Effort] 1.5j
[Fichiers touchés]
  - frontend/src/components/layout/Header.tsx (nouveau)
  - frontend/src/components/layout/Breadcrumb.tsx (nouveau)
  - frontend/src/components/CommandPalette.tsx (nouveau, basé sur cmdk lib)
  - frontend/src/app/layout.tsx (intégration)
  - frontend/package.json (ajouter cmdk)
[Dépendances] T-F-02
[Description] Header avec breadcrumb dynamique (Sessions / [name] / Explore). Command palette cmd+k pour navigation rapide entre sessions, vues sauvegardées, pages. Indispensable workflow consultant.
[Acceptance criteria]
  - cmd+k ouvre palette < 100ms
  - Recherche fuzzy sur sessions et pages
  - a11y : palette piège focus, Esc ferme, navigation flèches
  - axe-core 0 violation
[Breaking changes] non
[Risques] cmdk lib (~15KB). Mitigation : dynamic import.
```

```
[ID] T-F-13
[Titre] Setup Storybook 8 (stories pour design system + viz)
[Phase] 0
[Effort] 1.5j
[Fichiers touchés]
  - frontend/.storybook/main.ts (nouveau)
  - frontend/.storybook/preview.tsx (nouveau)
  - frontend/src/components/ui/*.stories.tsx (1 par composant)
  - frontend/package.json (ajouter Storybook 8 + addons a11y, viewport, interactions)
  - frontend/.github/workflows/storybook.yml (nouveau, deploy preview Chromatic ou GH Pages)
[Dépendances] T-F-02
[Description] Storybook pour itérer sur le design system isolément, documenter variants, et tester visual + a11y addon. Servira aussi pour les viz Visx Phase 3 (test sans data réelle).
[Acceptance criteria]
  - `pnpm storybook` démarre, 7+ stories visibles
  - Addon a11y intégré sur chaque story (0 violation = bloquant CI)
  - Preview déployée publique pour review design
[Breaking changes] non
[Risques] sur-coût maintenance stories. Mitigation : stories minimales, pas de doc verbeuse.
```

```
[ID] T-F-14
[Titre] Theme tokens + dark mode strict (canvas/surface/text consistant WCAG AA)
[Phase] 0
[Effort] 1j
[Fichiers touchés]
  - frontend/src/app/globals.css (CSS variables :root et [data-theme=light])
  - frontend/tailwind.config.ts (mapper variables CSS)
  - frontend/src/components/layout/ThemeToggle.tsx (nouveau)
[Dépendances] T-F-02
[Description] Tokens stricts canvas/surface/surface-elevated/text-primary/text-muted/border/accent/danger/warn/success. Dark par défaut (consultant SEO travaille souvent tard). Light mode optionnel mais déclaré dès le départ pour éviter rework. Toutes valeurs validées contraste ≥ 4.5:1.
[Acceptance criteria]
  - Toggle persiste en localStorage, no flash on load (script inline avant React hydrate)
  - axe-core 0 violation contraste sur les 2 thèmes
  - Aucune couleur hex en dur dans composants (tout via tokens)
[Breaking changes] non
[Risques] flash dark→light au hydrate. Mitigation : script inline `<head>` qui set data-theme avant React.
```

---

## Phase 1 — Couverture API + tooling (22j)

```
[ID] T-F-15
[Titre] Génération client TS via openapi-typescript + openapi-fetch
[Phase] 1
[Effort] 1.5j
[Fichiers touchés]
  - frontend/scripts/generate-api-types.ts (nouveau)
  - frontend/src/lib/api-types.ts (généré)
  - frontend/src/lib/api-client.ts (nouveau, openapi-fetch wrapper)
  - frontend/package.json (scripts + deps)
  - frontend/.github/workflows/frontend-ci.yml (job check types stale)
[Dépendances] T-B-01 (backend expose /openapi.json typé strict, plus de dict[str, Any])
[Description] Pipeline `pnpm gen:api` qui pull /openapi.json du backend → génère types via openapi-typescript → wrapper openapi-fetch typé. CI échoue si types committed != types regenerated (force discipline). Tous les nouveaux fetch passent par ce client.
[Acceptance criteria]
  - 0 `any` dans api-client.ts
  - Test : changer endpoint backend casse compilation TS frontend
  - openapi-fetch < 5KB gzip
[Breaking changes] oui (lib/api.ts disparaît progressivement)
[Risques] dérive backend/frontend. Mitigation : CI bloquante.
```

```
[ID] T-F-16
[Titre] Migrer tous les fetch vers TanStack Query + client typé
[Phase] 1
[Effort] 2.5j
[Fichiers touchés]
  - frontend/src/hooks/queries/*.ts (nouveau, 1 hook par endpoint)
  - frontend/src/hooks/mutations/*.ts (nouveau)
  - SUPPRIMER frontend/src/lib/api.ts (legacy)
  - tous les composants/pages qui faisaient fetch direct
[Dépendances] T-F-15, T-F-06
[Description] 1 hook par endpoint backend (17 endpoints actuels + 10 nouveaux). Convention : `useSessionStats(sessionId, filters)` retourne `{ data, isLoading, error }`. Mutations avec onSuccess invalidate. Cache global 60s, stale-while-revalidate.
[Acceptance criteria]
  - 0 `fetch(` direct dans composants (sauf uploader XHR)
  - Tests Vitest sur 5 hooks critiques (useSessions, useSessionStats, useTopUrls, useTimeline, useBots) avec MSW
[Breaking changes] non
[Risques] cache miss → 27 fetch au premier load. Mitigation : prefetch côté server component pour data above-the-fold.
```

```
[ID] T-F-17
[Titre] Endpoint orphans : page /sessions/[id]/orphans avec table virtualisée
[Phase] 1
[Effort] 2j
[Fichiers touchés]
  - frontend/src/app/sessions/[id]/orphans/page.tsx (nouveau)
  - frontend/src/components/sessions/OrphansTable.tsx (nouveau)
  - frontend/src/components/ui/DataTable.tsx (nouveau, TanStack Table + virtualisation)
  - frontend/src/hooks/queries/useOrphans.ts (nouveau)
  - frontend/e2e/orphans.spec.ts (nouveau)
[Dépendances] T-F-16, T-B-05 (endpoint orphans avec cursor pagination)
[Description] Page dédiée orphans (URLs crawlées par bots mais pas dans le sitemap connu). Table virtualisée TanStack Table + react-virtuoso pour gérer 50k+ lignes. Colonnes : URL, hits Googlebot 30j, status code modal, depth, premier vu, dernier vu. Filtres : status code, hits min, période. Export CSV.
[Acceptance criteria]
  - Test Playwright : 10k orphans rendus, scroll fluide 60fps (Performance API check)
  - DataTable réutilisable (sera utilisée pour stale, by-template, top-urls)
  - axe-core 0 violation (table sémantique avec aria-rowcount, aria-colcount)
[Breaking changes] non
[Risques] virtualisation casse copy-paste lignes invisibles. Mitigation : bouton "copier vue" qui copie buffer complet.
```

```
[ID] T-F-18
[Titre] Endpoint stale : page /sessions/[id]/stale (pages indexées non crawlées)
[Phase] 1
[Effort] 1.5j
[Fichiers touchés]
  - frontend/src/app/sessions/[id]/stale/page.tsx (nouveau)
  - frontend/src/components/sessions/StaleTable.tsx (nouveau)
  - frontend/src/hooks/queries/useStale.ts (nouveau)
[Dépendances] T-F-17 (DataTable), T-B-06
[Description] Pages référencées (sitemap/CSV import) non crawlées par Googlebot depuis N jours. Filtre période N (7/14/30/60/90j). Table virtualisée. Export CSV. Lien vers Search Console (template URL configurable).
[Acceptance criteria]
  - Test Playwright : filtre 30j → 60j change le résultat
  - Test : tri par "dernière visite" fonctionne
[Breaking changes] non
[Risques] aucun
```

```
[ID] T-F-19
[Titre] Endpoint by-template : page /sessions/[id]/templates avec drill-down
[Phase] 1
[Effort] 2j
[Fichiers touchés]
  - frontend/src/app/sessions/[id]/templates/page.tsx (nouveau)
  - frontend/src/components/sessions/TemplatesTable.tsx (nouveau)
  - frontend/src/hooks/queries/useByTemplate.ts (nouveau)
[Dépendances] T-F-17, T-B-07
[Description] Vue par template : pour chaque template (PDP, PLP, blog, etc.), afficher count URLs / hits Googlebot 30j / hits IA bots 30j / waste % / avg TTFB / status mix. Click ligne → drill vers explore filtré sur ce template.
[Acceptance criteria]
  - Click template → URL /explore?template=PDP avec filtre pré-rempli
  - Toutes les colonnes triables
[Breaking changes] non
[Risques] —
```

```
[ID] T-F-20
[Titre] Endpoint mobile-first : page /sessions/[id]/mobile-first (ratio Smartphone/Desktop bot)
[Phase] 1
[Effort] 1.5j
[Fichiers touchés]
  - frontend/src/app/sessions/[id]/mobile-first/page.tsx (nouveau)
  - frontend/src/components/sessions/MobileFirstChart.tsx (nouveau, donut + timeline ratio)
  - frontend/src/hooks/queries/useMobileFirst.ts (nouveau)
[Dépendances] T-F-16, T-B-08
[Description] Affiche ratio Googlebot Smartphone vs Desktop. Donut global + timeline 30j ratio. Liste URLs encore crawlées principalement par Desktop (mauvais signe en 2026). Indicateur santé Mobile-First Indexing.
[Acceptance criteria]
  - Si ratio Desktop > 20% → bandeau warning visible
  - Test : tooltip donut avec % et compte
[Breaking changes] non
[Risques] —
```

```
[ID] T-F-21
[Titre] Endpoint ttfb : page /sessions/[id]/performance (TTFB par template + p50/p95)
[Phase] 1
[Effort] 1.5j
[Fichiers touchés]
  - frontend/src/app/sessions/[id]/performance/page.tsx (nouveau)
  - frontend/src/components/sessions/TtfbDistribution.tsx (nouveau)
  - frontend/src/hooks/queries/useTtfb.ts (nouveau)
[Dépendances] T-F-16, T-B-09
[Description] Histogramme distribution TTFB (buckets 0-200ms / 200-500 / 500-1000 / 1-2s / >2s). Par template, par bot. p50/p75/p95 affichés. Liste URLs slowest 100.
[Acceptance criteria]
  - Tooltip histogramme avec count + %
  - Tri slowest URLs
[Breaking changes] non
[Risques] —
```

```
[ID] T-F-22
[Titre] Endpoint status-codes + DELETE session + enrich
[Phase] 1
[Effort] 2j
[Fichiers touchés]
  - frontend/src/components/sessions/StatusCodesBreakdown.tsx (nouveau, intégré dans page détail)
  - frontend/src/components/sessions/DeleteSessionDialog.tsx (nouveau)
  - frontend/src/components/sessions/EnrichDialog.tsx (nouveau, upload CSV)
  - frontend/src/hooks/mutations/useDeleteSession.ts (nouveau)
  - frontend/src/hooks/mutations/useEnrichSession.ts (nouveau)
[Dépendances] T-F-16, T-B-02 (DELETE), T-B-10 (enrich)
[Description] Status codes breakdown (donut 2xx/3xx/4xx/5xx + drill par code) sur page détail. Bouton Delete avec dialog confirmation typed-name (style GitHub). Bouton Enrich qui ouvre dialog upload CSV (URL list pour calculer orphans).
[Acceptance criteria]
  - Delete demande de retaper le nom de session pour confirmer
  - Mutation enrich invalide cache orphans après succès
  - Toast notification succès/échec
[Breaking changes] non
[Risques] suppression accidentelle. Mitigation : confirmation typed-name + soft delete backend.
```

```
[ID] T-F-23
[Titre] Refactor page détail [id] (862 lignes → 6 composants modulaires)
[Phase] 1
[Effort] 3j
[Fichiers touchés]
  - frontend/src/app/sessions/[id]/page.tsx (réduit < 100 lignes, juste layout + Suspense)
  - frontend/src/components/sessions/detail/HeaderSection.tsx (nouveau)
  - frontend/src/components/sessions/detail/KpiGrid.tsx (nouveau)
  - frontend/src/components/sessions/detail/TimelineSection.tsx (nouveau)
  - frontend/src/components/sessions/detail/BotsSection.tsx (nouveau)
  - frontend/src/components/sessions/detail/StatusSection.tsx (nouveau)
  - frontend/src/components/sessions/detail/TopUrlsSection.tsx (nouveau)
[Dépendances] T-F-11, T-F-16
[Description] Splitter le monstre 862 lignes en 6 composants client lazy-loadés (Suspense par section). Chaque section a son own loading skeleton. Permet d'afficher above-the-fold rapidement et de lazy-loader le reste.
[Acceptance criteria]
  - Aucun composant > 250 lignes
  - Test Playwright : header + KPIs visibles < 800ms (FCP), timeline < 1.5s
  - Lighthouse perf ≥ 90 sur cette page
[Breaking changes] non
[Risques] over-fragmentation. Mitigation : 6 sections logiques, pas plus.
```

```
[ID] T-F-24
[Titre] FilterBar composant réutilisable + sync URL params
[Phase] 1
[Effort] 2j
[Fichiers touchés]
  - frontend/src/components/filters/FilterBar.tsx (nouveau)
  - frontend/src/components/filters/DateRangePicker.tsx (nouveau, basé sur react-day-picker)
  - frontend/src/components/filters/BotFilter.tsx (nouveau, multi-select)
  - frontend/src/components/filters/StatusFilter.tsx (nouveau)
  - frontend/src/components/filters/UrlPatternFilter.tsx (nouveau, regex avec validation)
  - frontend/src/hooks/useFiltersFromUrl.ts (nouveau, parse/sérialise filters via nuqs)
[Dépendances] T-F-02
[Description] Composant FilterBar composable avec presets (Last 7d / 14d / 30d / 90d / custom). Sync 2-way avec URL params via nuqs (lib type-safe URL params). Permet partage URL = partage état d'analyse complet.
[Acceptance criteria]
  - Test Playwright : filtre date → URL change → reload → filtre restauré
  - Test : copy URL et paste autre onglet → même état
  - axe-core 0 violation (date picker keyboard nav, Esc ferme)
[Breaking changes] non
[Risques] nuqs (~6KB). Acceptable.
```

```
[ID] T-F-25
[Titre] Bundle analyzer + code splitting agressif
[Phase] 1
[Effort] 1j
[Fichiers touchés]
  - frontend/next.config.ts
  - tous les composants chart/dialog (ajout `dynamic()` import)
[Dépendances] T-F-23
[Description] Audit bundle analyze, dynamic import sur composants > 20KB (charts, dialogs, command palette). Cible First Load JS < 200KB par route.
[Acceptance criteria]
  - First Load JS / route < 200KB sur toutes les routes existantes
  - Lighthouse perf ≥ 90
[Breaking changes] non
[Risques] —
```

---

## Phase 2 — Workbench analytique (27j)

```
[ID] T-F-26
[Titre] Page /sessions/[id]/explore — squelette workbench (3 panneaux)
[Phase] 2
[Effort] 2.5j
[Fichiers touchés]
  - frontend/src/app/sessions/[id]/explore/page.tsx (nouveau)
  - frontend/src/components/explore/ExploreLayout.tsx (nouveau, 3 panneaux resizable)
  - frontend/package.json (ajouter react-resizable-panels)
[Dépendances] T-F-24
[Description] Layout 3 panneaux resizables (style Botify Explore) : gauche = QueryBuilder, centre = Table résultats virtualisée, droite/bas = Aggregations live. Persistance ratio panneaux en localStorage.
[Acceptance criteria]
  - Drag bordure resize fluide
  - Layout sauvegardé entre sessions
  - Mobile : passe en stack vertical
[Breaking changes] non
[Risques] react-resizable-panels (~10KB). OK.
```

```
[ID] T-F-27
[Titre] QueryBuilder composable (filtres AND/OR, ajout dynamique, opérateurs)
[Phase] 2
[Effort] 4j
[Fichiers touchés]
  - frontend/src/components/explore/QueryBuilder.tsx (nouveau)
  - frontend/src/components/explore/FilterRow.tsx (nouveau)
  - frontend/src/lib/queryBuilder/types.ts (nouveau, DSL typé)
  - frontend/src/lib/queryBuilder/serialize.ts (nouveau, vers URL params + vers backend filter spec)
  - frontend/src/lib/queryBuilder/serialize.test.ts (nouveau)
[Dépendances] T-F-26, T-B-12
[Description] DSL filtres composables : champ (url/template/bot/status/depth/ttfb/hits) × opérateur (=/in/contains/regex/>=/<=/between) × valeur. Combinaison AND/OR via groupes. Sérialisation vers URL params + vers spec backend. Aperçu live count avant exécution. Sauvegarde vue.
[Acceptance criteria]
  - Test : 10 filtres composés → bonne URL → backend spec correcte
  - Validation regex côté UI (highlight rouge si invalide)
  - a11y : chaque filtre keyboard accessible, aria-live sur count
[Breaking changes] non
[Risques] complexité UX. Mitigation : presets templates ("URLs orphelines", "5xx Googlebot", "Slow PDPs") en 1 clic.
```

```
[ID] T-F-28
[Titre] DataTable avancée — tri multi-colonnes, pin, resize, hide
[Phase] 2
[Effort] 2.5j
[Fichiers touchés]
  - frontend/src/components/ui/DataTable.tsx (extension T-F-17)
  - frontend/src/components/ui/DataTableToolbar.tsx (nouveau)
  - frontend/src/hooks/useTablePreferences.ts (nouveau, localStorage)
[Dépendances] T-F-17
[Description] DataTable v2 : tri multi-colonnes (shift+click), pin colonnes left/right, resize colonnes (drag header), hide/show colonnes (menu), preferences persistées par session.
[Acceptance criteria]
  - 100k lignes scroll fluide 60fps
  - Test : pin URL column → scroll horizontal → URL toujours visible
  - axe-core sur table avancée = 0 violation
[Breaking changes] non
[Risques] complexité virtualisation + pin. Mitigation : utiliser TanStack Table 8 column pinning natif.
```

```
[ID] T-F-29
[Titre] Aggregations live panel (count, sum, avg, p50, p95 sur résultats filtrés)
[Phase] 2
[Effort] 2j
[Fichiers touchés]
  - frontend/src/components/explore/AggregationsPanel.tsx (nouveau)
  - frontend/src/hooks/queries/useExploreAggregations.ts (nouveau)
[Dépendances] T-F-27, T-B-12
[Description] Panel droit/bas qui affiche en temps réel pour le set filtré : total count, sum hits, avg/p50/p95 TTFB, distribution status codes (mini bar chart), top 5 templates. Mini-viz Visx Phase 3 réutilisée.
[Acceptance criteria]
  - Refresh < 500ms après changement filtre (debounced 300ms)
  - Test : changer filtre → aggs mis à jour
[Breaking changes] non
[Risques] backend lent sur agg. Mitigation : DuckDB rapide, cache 30s.
```

```
[ID] T-F-30
[Titre] Saved Views CRUD (création / édition / partage / favoris)
[Phase] 2
[Effort] 2.5j
[Fichiers touchés]
  - frontend/src/components/explore/SavedViewsMenu.tsx (nouveau)
  - frontend/src/components/explore/SaveViewDialog.tsx (nouveau)
  - frontend/src/hooks/queries/useSavedViews.ts (nouveau)
  - frontend/src/hooks/mutations/useSaveView.ts (nouveau)
[Dépendances] T-F-27, T-B-11
[Description] Menu déroulant avec views sauvegardées (mes views + globales). Dialog création (nom, description, scope session/global). Bouton update view courante. Star pour favoris (en haut). URL partagée = view encodée.
[Acceptance criteria]
  - Test : créer view → reload → la retrouver
  - Toast confirmation + erreur
  - axe-core 0 violation
[Breaking changes] non
[Risques] —
```

```
[ID] T-F-31
[Titre] Export CSV / Excel / JSON / Parquet (vue courante)
[Phase] 2
[Effort] 2j
[Fichiers touchés]
  - frontend/src/components/ui/ExportButton.tsx (nouveau)
  - frontend/src/lib/export/csv.ts (nouveau, génération côté client < 10k rows)
  - frontend/src/lib/export/xlsx.ts (nouveau, dynamic import xlsx)
  - frontend/src/lib/export/server.ts (nouveau, fallback streaming backend pour > 10k)
[Dépendances] T-F-28, T-B-13
[Description] Bouton Export sur toute table/vue. Si < 10k rows : génération côté client (CSV trivial, Excel via xlsx lib lazy). Si > 10k : streaming backend (download direct via window.location). Format JSON pour pipelines, Parquet pour data scientists.
[Acceptance criteria]
  - Test : export 5k rows CSV → fichier valide UTF-8 BOM
  - Test : export 100k rows → bouton ouvre stream backend, progress visible
  - xlsx lib lazy (dynamic import, pas dans main bundle)
[Breaking changes] non
[Risques] xlsx lib (~600KB). Mitigation : dynamic import, sinon fallback CSV.
```

```
[ID] T-F-32
[Titre] Cursor-based pagination cohérente
[Phase] 2
[Effort] 1.5j
[Fichiers touchés]
  - frontend/src/components/ui/DataTable.tsx
  - frontend/src/hooks/usePaginatedQuery.ts (nouveau)
[Dépendances] T-F-28, T-B-12
[Description] Toutes les tables passent à cursor pagination (next_cursor depuis backend). useInfiniteQuery TanStack Query. Infinite scroll dans tables virtualisées. Plus de page numbers (incohérent sur datasets temporels).
[Acceptance criteria]
  - Test : scroll bas → load page suivante automatiquement
  - Indicateur "loading more" en bas de table
[Breaking changes] non
[Risques] —
```

```
[ID] T-F-33
[Titre] URL state sharing — encoder vues complètes en URL
[Phase] 2
[Effort] 1.5j
[Fichiers touchés]
  - frontend/src/lib/urlState.ts (nouveau)
  - frontend/src/components/explore/ShareViewButton.tsx (nouveau)
[Dépendances] T-F-30
[Description] Encoder filtres + colonnes + tri + pin en URL compact (base64 + lz-string). Bouton "Copy link" qui copie URL avec toast confirmation. Permet partage Slack/email d'une vue exacte.
[Acceptance criteria]
  - URL < 2000 chars dans 95% cas
  - Test : encoder vue complexe → décoder → identique
[Breaking changes] non
[Risques] URL trop longue. Mitigation : si > 2000 chars, stocker côté backend et URL = ID court.
```

```
[ID] T-F-34
[Titre] Preset analyses SEO (1-clic configurations)
[Phase] 2
[Effort] 1.5j
[Fichiers touchés]
  - frontend/src/components/explore/PresetMenu.tsx (nouveau)
  - frontend/src/lib/presets.ts (nouveau, 12 presets initiaux)
[Dépendances] T-F-30
[Description] 12 presets : "Top crawl waste", "URLs 5xx Googlebot", "Slow PDPs (TTFB > 1s)", "Orphans hit régulièrement", "Pages indexées non crawlées 30j", "IA bots vs Search ratio", "Spoof suspects", "404 multi-bots", "Templates sous-crawlés", "Mobile vs Desktop par template", "Hits par profondeur", "Status mix par section". Chaque preset = vue pré-configurée (filtres + colonnes + tri).
[Acceptance criteria]
  - 12 presets fonctionnels chacun lance une vue valide
  - Test Playwright : click preset "Slow PDPs" → bonne URL params + bons résultats
[Breaking changes] non
[Risques] —
```

---

## Phase 3 — Visualisations Botify-grade (28j)

```
[ID] T-F-35
[Titre] Setup Visx + abstractions chart (ChartContainer, useChartTheme, Tooltip)
[Phase] 3
[Effort] 1.5j
[Fichiers touchés]
  - frontend/package.json (ajouter @visx/* packages : axis, scale, shape, group, hierarchy, sankey, heatmap, gradient, tooltip, legend, brush, zoom, responsive)
  - frontend/src/components/charts/ChartContainer.tsx (nouveau, ResponsiveSVG wrapper)
  - frontend/src/components/charts/ChartTooltip.tsx (nouveau, basé sur @visx/tooltip)
  - frontend/src/lib/charts/colors.ts (nouveau, palettes WCAG AA)
  - frontend/src/lib/charts/scales.ts (nouveau, niceTicks corrigé)
[Dépendances] T-F-14
[Description] Socle Visx : container responsive (ResizeObserver), tooltip stylé cohérent design system, palettes accessibles (vérifiées avec simulateur daltonien). Fix le bug niceTicks sur puissances de 10 (bug actuel TimelineChart).
[Acceptance criteria]
  - Tests Vitest sur niceTicks (cas 0-1, 0-10, 0-100, 0-1000, edge cases)
  - Stories Storybook ChartContainer avec différents ratios
  - Bundle Visx total < 80KB gzip (tree-shaking effectif)
[Breaking changes] non
[Risques] Visx volumineux si mal tree-shaké. Mitigation : import nominal `from '@visx/scale'`, pas de `import * from`.
```

```
[ID] T-F-36
[Titre] Heatmap URL × jour (intensité crawl, hover, click drill)
[Phase] 3
[Effort] 3.5j
[Fichiers touchés]
  - frontend/src/components/charts/CrawlHeatmap.tsx (nouveau)
  - frontend/src/components/charts/CrawlHeatmap.stories.tsx (nouveau)
  - frontend/src/components/charts/CrawlHeatmap.test.tsx (nouveau)
  - frontend/src/hooks/queries/useCrawlHeatmap.ts (nouveau)
[Dépendances] T-F-35, T-B-14
[Description] Heatmap 30 jours × top 50 URLs (ou par template). Couleur = nb hits Googlebot. Hover tooltip URL + jour + count. Click cellule → drill explore filtré sur cette URL+jour. Brush horizontal pour zoom période. Switch URL/Template/Section.
[Acceptance criteria]
  - 50×30 = 1500 cells rendu < 200ms
  - axe-core : alternative texte (aria-label) avec données structurées (table sr-only)
  - Tests : tooltip apparaît au hover, click navigue
[Breaking changes] non
[Risques] perf SVG 1500 cells. Mitigation : si > 5000 cells, switcher vers canvas via @visx/heatmap.
```

```
[ID] T-F-37
[Titre] Sankey Status → Template → Bot family (interactif)
[Phase] 3
[Effort] 3j
[Fichiers touchés]
  - frontend/src/components/charts/CrawlSankey.tsx (nouveau)
  - frontend/src/components/charts/CrawlSankey.stories.tsx (nouveau)
  - frontend/src/components/charts/CrawlSankey.test.tsx (nouveau)
  - frontend/src/hooks/queries/useSankeyData.ts (nouveau)
[Dépendances] T-F-35, T-B-15
[Description] Sankey 3 niveaux (Status code → Template → Bot family). Hover lien : highlight chemin complet. Click nœud : filtre explore. Réordonnable (drag nœuds). Animation transitions sur changement filtre.
[Acceptance criteria]
  - Test : hover lien → tooltip avec count flow + %
  - axe-core : alternative table sr-only
  - Bundle @visx/sankey lazy-loadé
[Breaking changes] non
[Risques] illisibilité si trop de nœuds. Mitigation : top-N par niveau (max 10 templates, max 5 bot families, autres = "Other").
```

```
[ID] T-F-38
[Titre] Scatter Profondeur × hits Googlebot (zoom + brush)
[Phase] 3
[Effort] 2j
[Fichiers touchés]
  - frontend/src/components/charts/DepthCrawlScatter.tsx (nouveau)
  - frontend/src/components/charts/DepthCrawlScatter.stories.tsx (nouveau)
[Dépendances] T-F-35, T-B-07
[Description] Scatter X=profondeur, Y=hits Googlebot 30j (log scale), couleur=template, taille=PageRank si dispo. Brush 2D pour zoom rectangle. Click point → drill URL.
[Acceptance criteria]
  - 50k points fluide (Visx + canvas si > 5k)
  - Tooltip URL au hover
  - Légende interactive (toggle templates)
[Breaking changes] non
[Risques] —
```

```
[ID] T-F-39
[Titre] Treemap by_template pondéré hits, couleur = waste %
[Phase] 3
[Effort] 2.5j
[Fichiers touchés]
  - frontend/src/components/charts/TemplateTreemap.tsx (nouveau)
  - frontend/src/components/charts/TemplateTreemap.stories.tsx (nouveau)
[Dépendances] T-F-35, T-B-16
[Description] Treemap @visx/hierarchy. Taille rectangle = total hits Googlebot. Couleur = waste % (ratio hits sur URLs non-indexables). Hover tooltip détails. Click drill template.
[Acceptance criteria]
  - Légende couleur (gradient 0-100% waste)
  - Tooltip avec template + hits + waste %
  - axe-core : alternative table
[Breaking changes] non
[Risques] —
```

```
[ID] T-F-40
[Titre] Stacked area timeline multi-séries (bots, status, templates)
[Phase] 3
[Effort] 2.5j
[Fichiers touchés]
  - frontend/src/components/charts/StackedAreaTimeline.tsx (nouveau)
  - frontend/src/components/charts/StackedAreaTimeline.stories.tsx (nouveau)
[Dépendances] T-F-35
[Description] Stacked area timeline. Selector série : "By bot" (Googlebot, Bingbot, GPTBot, etc.) / "By status" (2xx/3xx/4xx/5xx) / "By template". Tooltip avec breakdown au point de hover. Légende interactive (click toggle série).
[Acceptance criteria]
  - 365 jours fluide
  - Test : toggle série fonctionne, autre séries reflow
[Breaking changes] non
[Risques] —
```

```
[ID] T-F-41
[Titre] Refonte TimelineChart — tooltip, brush, zoom, annotations, multi-séries
[Phase] 3
[Effort] 3j
[Fichiers touchés]
  - frontend/src/components/TimelineChart.tsx (réécrit avec Visx)
  - frontend/src/components/TimelineChart.test.tsx (nouveau)
  - frontend/src/hooks/queries/useAnnotations.ts (nouveau)
[Dépendances] T-F-35, T-B-17 (annotations endpoint)
[Description] Réécriture complète : tooltip vertical line + valeurs séries au hover, brush bas pour zoom période, zoom molette, annotations releases (markers verticaux + label) lues depuis backend, multi-séries toggleables.
[Acceptance criteria]
  - Fix bug niceTicks puissances de 10 (test unitaire dédié)
  - Test : zoom brush → axe X resize
  - axe-core 0 violation
[Breaking changes] oui (props change)
[Risques] —
```

```
[ID] T-F-42
[Titre] Status code distribution (donut + drill par code)
[Phase] 3
[Effort] 1.5j
[Fichiers touchés]
  - frontend/src/components/charts/StatusDonut.tsx (nouveau)
  - frontend/src/components/charts/StatusDonut.stories.tsx (nouveau)
[Dépendances] T-F-35
[Description] Donut 2xx/3xx/4xx/5xx. Click slice → drill modal avec breakdown détaillé (200/301/302/304/404/410/500/502/503...). Couleurs WCAG AA.
[Acceptance criteria]
  - Test : click slice → modal s'ouvre avec sub-breakdown
  - a11y : keyboard nav slices, aria-label
[Breaking changes] non
[Risques] —
```

```
[ID] T-F-43
[Titre] TtfbDistribution histogram + percentiles markers
[Phase] 3
[Effort] 1.5j
[Fichiers touchés]
  - frontend/src/components/charts/TtfbHistogram.tsx (nouveau)
  - frontend/src/components/charts/TtfbHistogram.stories.tsx (nouveau)
[Dépendances] T-F-35
[Description] Histogramme bins TTFB. Lignes verticales p50/p75/p95 avec labels. Click bin → drill URLs slow.
[Acceptance criteria]
  - Test : percentile lines positionnées correctement
[Breaking changes] non
[Risques] —
```

```
[ID] T-F-44
[Titre] Funnel crawl (Discovered → Crawled → Indexable → Indexed)
[Phase] 3
[Effort] 2.5j
[Fichiers touchés]
  - frontend/src/components/charts/CrawlFunnel.tsx (nouveau)
  - frontend/src/components/charts/CrawlFunnel.stories.tsx (nouveau)
[Dépendances] T-F-35
[Description] Funnel custom Visx (4 étapes, taille proportionnelle, drop-off rate par étape). Permet diagnostic rapide "où se perd le crawl".
[Acceptance criteria]
  - Test : drop-off % affichés
  - a11y : alternative table
[Breaking changes] non
[Risques] —
```

```
[ID] T-F-45
[Titre] Lazy-loading systématique des viz + skeleton chart
[Phase] 3
[Effort] 1.5j
[Fichiers touchés]
  - frontend/src/components/charts/LazyChart.tsx (nouveau, wrapper dynamic + Suspense)
  - frontend/src/components/charts/ChartSkeleton.tsx (nouveau)
[Dépendances] T-F-35..T-F-44
[Description] Wrapper qui dynamic import chaque chart. Skeleton réaliste (pas spinner). Intersection Observer : ne load que si dans viewport. Économise bundle initial.
[Acceptance criteria]
  - First Load JS reste < 200KB sur page détail malgré 5 charts
  - Test Playwright : scroll vers chart → load déclenché
[Breaking changes] non
[Risques] —
```

---

## Phase 4 — Pages dédiées + Insights (38.5j)

```
[ID] T-F-46
[Titre] Page /ai-bots — compliance robots.txt + ratio Search/IA + GEO/AEO
[Phase] 4
[Effort] 3.5j
[Fichiers touchés]
  - frontend/src/app/sessions/[id]/ai-bots/page.tsx (nouveau)
  - frontend/src/components/ai-bots/ComplianceTable.tsx (nouveau)
  - frontend/src/components/ai-bots/AiVsSearchRatio.tsx (nouveau)
  - frontend/src/components/ai-bots/AiBotTimeline.tsx (nouveau)
  - frontend/src/components/ai-bots/TopSectionsByAiBot.tsx (nouveau)
  - frontend/src/hooks/queries/useAiBotsAnalytics.ts (nouveau)
[Dépendances] T-F-35, T-B-21
[Description] Page dédiée IA bots. (1) Compliance table : pour chaque bot IA détecté (GPTBot, ClaudeBot, PerplexityBot, CCBot, Google-Extended, Bytespider, Amazonbot, OAI-SearchBot), check robots.txt (allow/disallow) + ce que le site fait réellement (hits 30j) → flag mismatch. (2) Ratio Search vs IA (donut + timeline 90j). (3) Top 20 sections crawlées par chaque IA bot. (4) Spoof rate par bot.
[Acceptance criteria]
  - Toutes les viz fonctionnelles avec data réelle
  - Mismatch robots.txt → bandeau warning
  - Test Playwright : toggle bot → data filtre
[Breaking changes] non
[Risques] dépend backend (T-B-21 robots.txt parser). Mitigation : fallback gracieux si data absente.
```

```
[ID] T-F-47
[Titre] Page /spoof-radar — timeline spoofs + top IPs spoofantes
[Phase] 4
[Effort] 2.5j
[Fichiers touchés]
  - frontend/src/app/sessions/[id]/spoof-radar/page.tsx (nouveau)
  - frontend/src/components/spoof/SpoofTimeline.tsx (nouveau)
  - frontend/src/components/spoof/TopSpoofIps.tsx (nouveau)
  - frontend/src/components/spoof/SpoofMap.tsx (nouveau, world map @visx/geo + GeoIP)
  - frontend/src/hooks/queries/useSpoofs.ts (nouveau)
[Dépendances] T-F-35, T-B-22
[Description] Détection spoofs (User-Agent dit Googlebot mais IP pas Google). Timeline volume spoofs/jour. Top 100 IPs spoofantes (table virtualisée). Carte monde répartition (si GeoIP backend). Bandeau alerte si > 1% du trafic = spoof.
[Acceptance criteria]
  - Test : timeline spoofs cohérente avec data
  - Lien "Block IPs" → export liste IPs format Cloudflare/htaccess
[Breaking changes] non
[Risques] @visx/geo + topojson (~80KB). Mitigation : lazy-load, world-110m simplified topojson.
```

```
[ID] T-F-48
[Titre] Page /insights — anomalies auto + ranking + dismiss
[Phase] 4
[Effort] 4j
[Fichiers touchés]
  - frontend/src/app/sessions/[id]/insights/page.tsx (nouveau)
  - frontend/src/components/insights/InsightCard.tsx (nouveau)
  - frontend/src/components/insights/InsightDetail.tsx (nouveau, drawer/modal)
  - frontend/src/components/insights/SeverityBadge.tsx (nouveau)
  - frontend/src/hooks/queries/useInsights.ts (nouveau)
  - frontend/src/hooks/mutations/useDismissInsight.ts (nouveau)
[Dépendances] T-F-35, T-B-18 (insights engine logs)
[Description] Liste insights auto-détectés (drop crawl par template, pic 5xx, nouveaux orphans, drop ratio Mobile/Desktop, IA bot crawl spike, spoof spike, TTFB regression). Trié par severity. Card avec titre / résumé / impact estimé / evidence (mini-chart) / CTA "Voir URLs concernées" → drill explore. Dismiss + snooze 7j.
[Acceptance criteria]
  - Test : 5 insights mock affichés avec mini-charts
  - Dismiss → invalide cache, l'insight disparaît
  - axe-core 0 violation
[Breaking changes] non
[Risques] mini-charts coûteux. Mitigation : sparkline Visx ultra-simple < 5KB.
```

```
[ID] T-F-49
[Titre] Page /compare — 2 sessions ou 2 périodes côte à côte avec deltas
[Phase] 4
[Effort] 4j
[Fichiers touchés]
  - frontend/src/app/sessions/compare/page.tsx (nouveau)
  - frontend/src/components/compare/SessionPicker.tsx (nouveau)
  - frontend/src/components/compare/PeriodPicker.tsx (nouveau)
  - frontend/src/components/compare/DeltaKpiGrid.tsx (nouveau)
  - frontend/src/components/compare/DeltaTable.tsx (nouveau)
  - frontend/src/components/compare/OverlaidTimeline.tsx (nouveau)
  - frontend/src/hooks/queries/useCompare.ts (nouveau)
[Dépendances] T-F-35, T-B-20
[Description] Comparaison 2 sessions (avant/après migration) ou 2 périodes même session (saisonnalité). KPIs avec deltas % colorés (vert/rouge). Table par template avec deltas. Timeline overlaid 2 séries. Diff URLs (gagnées/perdues). Use case clé migration : Was site healthy before, what changed.
[Acceptance criteria]
  - Test : sélectionner 2 sessions → KPIs deltas affichés
  - Sign visuel clair (rouge si KPI dégradé, contexte-aware : 5xx ↑ = rouge, mais Googlebot hits ↑ = vert)
[Breaking changes] non
[Risques] complexité UX. Mitigation : presets "Compare to last week" / "Compare to last month".
```

```
[ID] T-F-50
[Titre] Page /alerts — CRUD règles + historique déclenchements
[Phase] 4
[Effort] 3.5j
[Fichiers touchés]
  - frontend/src/app/alerts/page.tsx (nouveau)
  - frontend/src/app/alerts/[id]/page.tsx (nouveau, détail historique)
  - frontend/src/components/alerts/AlertForm.tsx (nouveau)
  - frontend/src/components/alerts/AlertsList.tsx (nouveau)
  - frontend/src/components/alerts/TriggersHistory.tsx (nouveau)
  - frontend/src/hooks/queries/useAlerts.ts (nouveau)
  - frontend/src/hooks/mutations/useAlertCrud.ts (nouveau)
[Dépendances] T-F-27, T-B-19
[Description] CRUD règles d'alerte. Form : metric (5xx_rate, googlebot_hits_drop, spoof_rate, etc.) + opérateur (>, <, >=, drop_pct) + threshold + window (1h, 24h, 7d) + channels (Slack webhook, email). Historique déclenchements par alerte avec timeline + lien session/URL trigger. Toggle enabled.
[Acceptance criteria]
  - Test : créer alerte → trigger simulé → notification visible dans history
  - Validation form (champs requis, threshold numérique)
[Breaking changes] non
[Risques] —
```

```
[ID] T-F-51
[Titre] Page /integrations — Slack/email/webhook setup
[Phase] 4
[Effort] 2j
[Fichiers touchés]
  - frontend/src/app/integrations/page.tsx (nouveau)
  - frontend/src/components/integrations/SlackCard.tsx (nouveau)
  - frontend/src/components/integrations/EmailCard.tsx (nouveau)
  - frontend/src/components/integrations/WebhookCard.tsx (nouveau)
  - frontend/src/components/integrations/TestButton.tsx (nouveau)
[Dépendances] T-B-23
[Description] Setup intégrations notifications. Slack : OAuth ou webhook URL + channel + test message. Email : adresse + frequency. Webhook generic : URL + headers JSON + payload template + test. Status badge connecté/erreur sur chaque card.
[Acceptance criteria]
  - Test : setup webhook → test → toast success
  - Secrets jamais affichés en clair (masqué après save)
[Breaking changes] non
[Risques] —
```

```
[ID] T-F-52
[Titre] Pages /projects (multi-projet) + /settings (API keys, profil)
[Phase] 4
[Effort] 4j
[Fichiers touchés]
  - frontend/src/app/projects/page.tsx (nouveau)
  - frontend/src/app/projects/[slug]/page.tsx (nouveau)
  - frontend/src/app/projects/new/page.tsx (nouveau)
  - frontend/src/app/settings/page.tsx (nouveau)
  - frontend/src/app/settings/api-keys/page.tsx (nouveau)
  - frontend/src/components/projects/ProjectCard.tsx (nouveau)
  - frontend/src/components/projects/ProjectForm.tsx (nouveau)
  - frontend/src/components/settings/ApiKeyTable.tsx (nouveau)
[Dépendances] T-B-24 (projects + api keys backend)
[Description] Multi-projet : un project = un site (domaine + bot user-agents pertinents + sessions associées + alertes scoped). API keys pour intégration audit-seo. Sidebar global affiche project switcher.
[Acceptance criteria]
  - Test : créer projet → switcher actif → sessions filtrées par projet
  - API key génération + révocation, copy-once display
[Breaking changes] oui (sessions deviennent scoped projet, migration data nécessaire backend)
[Risques] —
```

```
[ID] T-F-53
[Titre] Page /sql-explorer — DuckDB SQL sandbox style Datadog Logs
[Phase] 4
[Effort] 4.5j
[Fichiers touchés]
  - frontend/src/app/sessions/[id]/sql-explorer/page.tsx (nouveau)
  - frontend/src/components/sql/SqlEditor.tsx (nouveau, Monaco editor + duckdb dialect)
  - frontend/src/components/sql/SchemaSidebar.tsx (nouveau)
  - frontend/src/components/sql/QueryHistory.tsx (nouveau)
  - frontend/src/components/sql/ResultsTable.tsx (nouveau)
  - frontend/src/lib/sql/snippets.ts (nouveau, 20 templates)
  - frontend/src/hooks/mutations/useExecuteSql.ts (nouveau)
[Dépendances] T-F-28, T-B-25
[Description] SQL sandbox direct sur DuckDB session. Monaco editor avec autocompletion schéma (pull schema endpoint backend). Schema sidebar (tables + colonnes). Query history (localStorage). 20 snippets SEO ("Top 50 URLs by hits", "Crawl drop by template last 7 days", etc.). Results en DataTable. Export.
[Acceptance criteria]
  - Test : exécuter requête simple → résultats affichés
  - Autocompletion schéma fonctionne (Monaco completion provider)
  - Read-only (backend valide pas de DDL/DML)
  - axe-core sur Monaco (Microsoft assure WCAG AA, mais valider)
[Breaking changes] non
[Risques] Monaco lourd (~500KB). Mitigation : dynamic import + cdn provider, tolérable sur cette page avancée seulement.
```

```
[ID] T-F-54
[Titre] Annotations timeline (release markers CRUD)
[Phase] 4
[Effort] 2j
[Fichiers touchés]
  - frontend/src/components/annotations/AnnotationDialog.tsx (nouveau)
  - frontend/src/components/annotations/AnnotationsList.tsx (nouveau)
  - frontend/src/hooks/mutations/useAnnotations.ts (nouveau)
  - frontend/src/components/TimelineChart.tsx (intégrer markers)
[Dépendances] T-F-41, T-B-17
[Description] Création annotations (date, type [release/migration/incident/marketing], titre, description, couleur). Affichées sur toutes les timelines via marker vertical + label hover. Filter visibility par type.
[Acceptance criteria]
  - Test : créer annotation → visible dans timeline
  - Edit/delete inline
  - axe-core 0 violation
[Breaking changes] non
[Risques] —
```

```
[ID] T-F-55
[Titre] Onboarding tour interactif (1ère visite)
[Phase] 4
[Effort] 1.5j
[Fichiers touchés]
  - frontend/src/components/onboarding/Tour.tsx (nouveau, basé sur driver.js ou shepherd)
  - frontend/src/lib/onboarding/steps.ts (nouveau, scénario 8 étapes)
[Dépendances] T-F-26
[Description] Tour 8 étapes : upload logs → wait processing → vue détail → filtres → explore → save view → export → alerts. Skip option, replay depuis settings.
[Acceptance criteria]
  - Test : 1ère visite déclenche tour, skip persiste
  - axe-core 0 violation
  - Bundle driver.js (~8KB). OK.
[Breaking changes] non
[Risques] —
```

```
[ID] T-F-56
[Titre] i18n setup (FR/EN)
[Phase] 4
[Effort] 2.5j
[Fichiers touchés]
  - frontend/src/lib/i18n/index.ts (nouveau, next-intl ou fluent)
  - frontend/messages/fr.json (nouveau)
  - frontend/messages/en.json (nouveau)
  - frontend/src/components/layout/LanguageToggle.tsx (nouveau)
  - migration : tous les strings hardcodés → keys i18n
[Dépendances] T-F-12
[Description] next-intl (App Router compatible). 2 locales initiales (fr, en). Fallback en. Format dates/nombres locale-aware. Préparation OSS publication (EN obligatoire).
[Acceptance criteria]
  - Toutes pages traduites en FR + EN
  - Test : toggle locale → tout traduit
  - URL /en/... et /fr/... fonctionnent
[Breaking changes] oui (URL change si segment locale)
[Risques] travail manuel d'extraction strings. Mitigation : script grep auto pour identifier strings hardcodés.
```

```
[ID] T-F-57
[Titre] PWA + offline read-only (consult sessions sans backend)
[Phase] 4
[Effort] 1.5j
[Fichiers touchés]
  - frontend/src/app/manifest.ts (nouveau)
  - frontend/public/icon-*.png (nouveaux)
  - frontend/src/sw.ts (nouveau, service worker via next-pwa ou manuel)
[Dépendances] T-F-16
[Description] PWA installable. Cache TanStack Query persisté (idb-keyval). Lecture offline des sessions consultées. Indicateur "offline mode" si backend down.
[Acceptance criteria]
  - Lighthouse PWA passing
  - Test : couper backend → données cached restent visibles
[Breaking changes] non
[Risques] complexité service worker. Mitigation : strict opt-in (toggle dans settings).
```

```
[ID] T-F-58
[Titre] Tests Playwright e2e couverture phases 2-4 (workbench, viz, pages dédiées)
[Phase] 4
[Effort] 3j
[Fichiers touchés]
  - frontend/e2e/explore.spec.ts (nouveau)
  - frontend/e2e/charts.spec.ts (nouveau, screenshots viz)
  - frontend/e2e/ai-bots.spec.ts (nouveau)
  - frontend/e2e/insights.spec.ts (nouveau)
  - frontend/e2e/compare.spec.ts (nouveau)
  - frontend/e2e/alerts.spec.ts (nouveau)
  - frontend/e2e/sql-explorer.spec.ts (nouveau)
[Dépendances] T-F-46..T-F-57
[Description] Coverage e2e exhaustive scénarios consultant : (1) flow complet upload→explore→save view→share, (2) hover/click/drill sur chaque viz, (3) compare 2 sessions, (4) créer alerte + simulate trigger, (5) SQL query + export.
[Acceptance criteria]
  - 7 specs supplémentaires, > 80% couverture pages
  - CI passe en < 8min
  - Visual regression < 0.5%
[Breaking changes] non
[Risques] flaky tests. Mitigation : seed déterministe, retries=2.
```

```
[ID] T-F-59
[Titre] Documentation utilisateur in-app (help menu, tooltips KPI)
[Phase] 4
[Effort] 2j
[Fichiers touchés]
  - frontend/src/app/help/page.tsx (nouveau, MDX)
  - frontend/src/components/help/HelpButton.tsx (nouveau, header)
  - frontend/src/components/help/InfoTip.tsx (nouveau, ? au survol KPI)
  - frontend/content/help/*.mdx (12 fichiers initiaux)
[Dépendances] T-F-12
[Description] Page /help avec docs MDX (Getting started, Bot detection, Spoof analysis, How to interpret crawl waste, etc.). Bouton ? sur chaque KPI ouvre tooltip définition + lien vers section help. Préparation publique OSS.
[Acceptance criteria]
  - 12 articles initiaux
  - Recherche full-text sur help
  - axe-core 0 violation
[Breaking changes] non
[Risques] —
```

---

## Dépendances inter-domaines

### Tâches frontend dépendantes d'un travail backend (B = backend, M = marché)

| Tâche frontend | Dépend de | Description dépendance |
|---|---|---|
| T-F-06 | T-B-03 | Endpoint `/sessions/{id}/status` retournant état + progress % |
| T-F-07 | T-B-04 | Upload multipart resumable (idéalement TUS) |
| T-F-15 | T-B-01 | OpenAPI typé strict (response_model partout, plus de dict) |
| T-F-17 | T-B-05 | Endpoint orphans avec cursor pagination |
| T-F-18 | T-B-06 | Endpoint stale paginé |
| T-F-19 | T-B-07 | Endpoint by-template enrichi |
| T-F-20 | T-B-08 | Endpoint mobile-first ratio |
| T-F-21 | T-B-09 | Endpoint TTFB distribution |
| T-F-22 | T-B-02, T-B-10 | DELETE session + enrich CSV |
| T-F-27 | T-B-12 | Filter spec backend (DSL JSON) + cursor |
| T-F-29 | T-B-12 | Aggregations endpoint dynamique |
| T-F-30 | T-B-11 | Saved views CRUD |
| T-F-31 | T-B-13 | Export streaming |
| T-F-36 | T-B-14 | Heatmap aggregation endpoint |
| T-F-37 | T-B-15 | Sankey aggregation |
| T-F-38 | T-B-07 | by-template enrichi (PageRank join) |
| T-F-39 | T-B-16 | Treemap waste calc |
| T-F-41 | T-B-17 | Annotations CRUD |
| T-F-46 | T-B-21 | Robots.txt parser + IA bots compliance |
| T-F-47 | T-B-22 | Spoof detection enrichi (GeoIP) |
| T-F-48 | T-B-18 | Insights engine logs |
| T-F-49 | T-B-20 | Compare API (2 sessions, 2 périodes) |
| T-F-50 | T-B-19 | Alerts CRUD + scheduler |
| T-F-51 | T-B-23 | Integrations (Slack/webhook) |
| T-F-52 | T-B-24 | Multi-projet + API keys |
| T-F-53 | T-B-25 | SQL execute endpoint (read-only safe) |
| T-F-54 | T-B-17 | Annotations endpoint |

### Tâches frontend orientées par les findings marché (M)

| Tâche frontend | Justification marché |
|---|---|
| T-F-26..T-F-34 | Workbench Explore = différenciateur Botify/OnCrawl, gap principal vs concurrence |
| T-F-36..T-F-44 | 4 viz Botify-style identifiées comme manques critiques (heatmap, sankey, scatter, treemap) |
| T-F-46 | Page IA bots = positionnement OSS unique (Screaming Frog LFA et OnCrawl encore légers sur ce point) |
| T-F-47 | Spoof radar = différenciateur fort vs LFA |
| T-F-48 | Insights auto = ce qui passe d'un visualiseur à un assistant SEO |
| T-F-49 | Comparaison sessions = besoin vital migration/release, manque LFA |
| T-F-53 | SQL explorer = avantage DuckDB OSS unique, attire data-aware SEO |

---

## Roadmap critique path — minimum viable workbench prod

**Objectif** : avoir un outil utilisable en production (interne agence) avec workbench fonctionnel. ~80j.

### Sprint 1 — Foundations (3-4 semaines, 23.5j)
Toute la Phase 0 (T-F-01 à T-F-14). C'est le **prérequis non négociable**, on ne construit pas de workbench sur des bases pourries.

**Livrable** : 3 pages existantes refactor proprement, design system, a11y AA, tests Playwright + lighthouse CI verts, polling sessions, drag-drop upload avec progress. Bug `BACKEND_URL` fixé.

### Sprint 2 — API coverage (3 semaines, 22j)
Toute la Phase 1 (T-F-15 à T-F-25). Couverture des 17 endpoints + 10 manquants, refactor page détail [id] (page 862 lignes éclatée).

**Livrable** : 7 pages fonctionnelles (sessions, détail, upload, orphans, stale, templates, mobile-first, performance). Client TS typé, TanStack Query partout. FilterBar réutilisable.

### Sprint 3 — Workbench (3-4 semaines, 27j — phase critique)
Toute la Phase 2 (T-F-26 à T-F-34). C'est ici qu'on bascule de "visualiseur de logs" à "outil d'audit SEO".

**Livrable** : page Explore avec QueryBuilder + table virtualisée + agg live, saved views, export CSV/Excel, presets analyses SEO, URL state sharing.

### Sprint 4 — Viz Botify-grade priorité 1 (2 semaines, 13.5j sur 28j Phase 3)
Subset Phase 3 prioritaire : **T-F-35 (setup Visx) + T-F-36 (heatmap) + T-F-37 (sankey) + T-F-39 (treemap waste) + T-F-41 (refonte timeline) + T-F-45 (lazy loading)**. On reporte T-F-38, T-F-40, T-F-42, T-F-43, T-F-44 en post-MVP.

**Livrable** : workbench prod-ready avec 4 viz Botify-style critiques.

**Total critique path : ~86j (~17 semaines / 4 mois) à 1 dev frontend full-time.**

À l'issue : outil utilisable en agence interne, supérieur à Screaming Frog LFA, talonne Botify/OnCrawl sur les fondamentaux. Les Phase 3 restant (T-F-38/40/42/43/44) et Phase 4 entière (T-F-46 à T-F-59, 38.5j) constituent le **chemin de différenciation OSS** (insights auto, IA bots, spoof radar, compare, alerts, SQL explorer, multi-projet, i18n) — ~53j additionnels pour atteindre la cible best-in-class à 12-18 mois.

---

## Notes critiques

1. **Phase 0 est non négociable**. Bâtir un workbench sur le code actuel (95% inline styles, dead code, BACKEND_URL cassé en CSR, pas d'a11y, pas de tests) garantit l'échec à 6 mois. Les 23.5j Phase 0 sont l'investissement de base.

2. **TanStack Query > état serveur custom**. Le projet n'a actuellement aucun cache, ce qui fait 7 fetch SSR séquentiels par navigation. Migration TanStack Query (T-F-06, T-F-16) est l'unique levier perf majeur disponible.

3. **Visx > Recharts**. Recharts est plus simple mais limité (pas de heatmap propre, sankey absent, brush limité, customisation viz pénible). Visx (D3 headless) est la stack utilisée par Airbnb et la seule qui permet vraiment Botify-grade. Bundle géré par tree-shaking.

4. **Virtualisation indispensable**. 50k orphans, 100k URLs sur gros sites. Sans virtualisation (T-F-17, T-F-28) le DOM crashe. TanStack Table 8 + react-virtuoso est la combo prouvée.

5. **L'utilisateur a explicitement demandé "outil parfait > beau visuel rapide"**. La roadmap reflète cette priorité : 23.5j Phase 0 (rigueur) + 22j Phase 1 (couverture) + 27j Phase 2 (workbench) avant la moindre nouvelle viz. Un seul raccourci tentant — sauter le QueryBuilder (T-F-27, 4j) — serait fatal au positionnement vs Botify.

6. **Tests obligatoires partout**. Chaque tâche cite ses tests Playwright/Vitest/axe-core. Sans CI bloquante (T-F-09, T-F-10), le code régresse en 3 sprints.

7. **Bundle budget strict**. First Load JS < 200KB par route est tenable avec lazy loading agressif (T-F-25, T-F-45) + dynamic imports systématiques sur charts/dialogs/Monaco. Sans cette discipline, la page Explore atteindra 800KB+ avec Visx + Monaco + xlsx, ce qui tue mobile.
