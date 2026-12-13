# Roadmap Produit/Marché — logs-analyzer best-in-class

## Vision produit cible

**Positionnement** : "Le Botify open-source pour l'ère post-Google — analyse de logs SEO classique + observabilité native des bots IA génératifs (GPTBot, ClaudeBot, PerplexityBot, etc.)."

**USP** :
1. Seul outil log analyzer (commercial ou OSS) avec classification + reporting first-class des 12+ bots IA génératifs et un score GEO/AEO actionnable
2. Open source AGPL-3.0 = self-hosted, data sovereignty, intégrable dans stack agence sans coût licence (vs Botify ~50k€/an)
3. Stack moderne (DuckDB + FastAPI + Next.js) = 10x plus rapide que SF LFA (SQLite) et déployable en 1 commande Docker
4. Croisements natifs (sitemap × logs × GSC × crawl) au niveau Botify, sans usine à gaz

**Personas cibles** :
- **P1 (primaire)** : Consultant SEO technique en agence (10-50 clients, audits récurrents) — veut auditer rapidement le crawl waste, détecter les patterns ignorés par Googlebot, livrer un rapport client
- **P2** : Lead SEO in-house e-commerce (>100k URLs) — surveille quotidiennement le crawl Googlebot + maintenant les bots IA, alerting sur drops, cron sur logs Cloudflare Logpush
- **P3** : Consultant SEO indépendant freelance — veut une alternative gratuite à SF LFA, output CSV/Sheets pour livrables clients
- **P4 (différenciant)** : SEO/GEO strategist (nouveau métier 2026) — surveille la couverture IA bots, optimise pour ChatGPT/Claude/Perplexity citations

**Critère de succès à 12 mois** : 1000+ stars GitHub, 100+ déploiements identifiés (telemetry opt-in), 3+ articles agences listant l'outil dans leur stack, 1 talk conférence SEO majeure (BrightonSEO, SMX).

---

## Tableau récapitulatif

| Phase | Nb tâches | Effort total (j-dev) | Score marché atteint | Durée calendaire (1 dev FT) |
|---|---|---|---|---|
| 0 — Hygiène data | 7 | 14j | 9/20 | 3 sem |
| 1 — Parité SF LFA | 11 | 35j | 13/20 | 7 sem |
| 2 — Parité Botify/OnCrawl | 12 | 58j | 17/20 | 12 sem |
| 3 — Différenciation IA bots | 8 | 22j | 18.5/20 | 4-5 sem |
| 4 — Productisation OSS + écosystème | 10 | 38j | 19/20 + traction | 8 sem |
| **Total** | **48** | **167j** | **19/20** | **~34 sem (8 mois 1 dev FT)** |

---

## Phase 0 — Hygiène data (fondations crédibilité)

### T-M-01
- **[Titre]** Implémenter retention policy par session
- **[Phase]** 0
- **[Effort]** 1.5j
- **[Endpoints backend nécessaires]** `PATCH /sessions/{id}/retention` body `{retention_days: int|null, auto_delete: bool}` ; cron Celery beat `purge_expired_sessions` quotidien
- **[Composants frontend nécessaires]** `SessionSettingsPanel` (page `/sessions/[id]/settings`), champ "Conservation des données" avec presets (30j / 90j / 1an / illimité), bandeau warning "Cette session expire dans X jours"
- **[Dépendances]** T-B-01 (table `sessions.retention_days`)
- **[User story]** En tant que lead SEO, je veux fixer une rétention de 90 jours par session pour respecter mon RGPD interne et ne pas saturer le disque
- **[Use cases répondus]** N/A (hygiène)
- **[Concurrent qui le fait]** Botify (rétention configurable par projet, default 13 mois) ; OnCrawl idem ; SF LFA non (stockage local user-managed)
- **[Différenciation possible]** UI explicite avec impact disque visible ("Cette session occupe 234 MB, expire dans 45j")
- **[Acceptance criteria fonctionnels]**
  - User peut définir retention 1-3650j ou null
  - Cron purge sessions expirées et marque `deleted_at`
  - Hits associés sont supprimés en cascade
  - Notification UI 7j avant expiration
  - Logs structlog "session_purged" avec audit_id, hits_deleted_count
- **[Risques produit]** Suppression accidentelle de data critique → mitigation : confirmation 2 étapes + soft delete avec recovery 7j

### T-M-02
- **[Titre]** Nettoyage automatique sessions abandonnées (zombies)
- **[Phase]** 0
- **[Effort]** 1j
- **[Endpoints backend nécessaires]** Cron `cleanup_zombie_sessions` (sessions créées sans upload depuis >7j)
- **[Composants frontend nécessaires]** Badge "Session vide" sur la liste + lien "Supprimer"
- **[Dépendances]** —
- **[User story]** En tant qu'admin, je veux que les sessions vides créées par erreur disparaissent pour ne pas polluer la liste
- **[Use cases répondus]** N/A (hygiène)
- **[Concurrent qui le fait]** Aucun explicitement
- **[Différenciation possible]** Notification email à l'owner avant purge
- **[Acceptance criteria fonctionnels]**
  - Sessions sans hits depuis création >7j marquées zombie
  - Email/notif envoyé J-2
  - Purge effective à J+7
  - Bouton "Conserver" annule la purge
- **[Risques produit]** Faux positifs (utilisateur en cours d'analyse longue) → flag manuel "Préserver"

### T-M-03
- **[Titre]** Dédup hits sur re-upload du même fichier
- **[Phase]** 0
- **[Effort]** 2j
- **[Endpoints backend nécessaires]** `POST /sessions/{id}/upload` calcule hash SHA-256 du fichier ; rejette si déjà ingéré (header `X-File-Hash`) ou option `?mode=replace|append|skip`
- **[Composants frontend nécessaires]** `UploadDialog` avec mode picker (Append / Replace / Skip si déjà ingéré), affichage liste fichiers déjà uploadés avec hash + date
- **[Dépendances]** T-B-02 (table `session_files` avec hash)
- **[User story]** En tant que consultant, je veux pouvoir re-uploader un fichier de logs sans dupliquer mes hits, ou explicitement remplacer/append
- **[Use cases répondus]** N/A (hygiène) + prérequis #18 (URLs découvertes par jour exact)
- **[Concurrent qui le fait]** SF LFA non (recompute total à chaque import) ; Botify oui (ingestion idempotente)
- **[Différenciation possible]** Détection dédup au niveau ligne (hash hit) en plus du fichier (utile si fichier réécrit avec append)
- **[Acceptance criteria fonctionnels]**
  - Upload identique 2x ne double pas les hits
  - Mode `replace` purge l'ancien fichier puis ingère
  - Mode `append` ignore les lignes déjà présentes (par hash ligne)
  - UI montre liste fichiers ingérés avec actions
- **[Risques produit]** Performance hash sur fichier 2GB → streaming hash + index sur (session_id, file_hash)

### T-M-04
- **[Titre]** Validation upload (format, taille, extension, parser preview)
- **[Phase]** 0
- **[Effort]** 1.5j
- **[Endpoints backend nécessaires]** `POST /sessions/{id}/upload/preview` (parse 100 premières lignes, retourne format détecté + champs + erreurs) ; validation taille <2GB (config), MIME type
- **[Composants frontend nécessaires]** `UploadDialog` étape 1 = drag&drop + preview tableau 10 lignes parsées + détection format (Apache combined / NCSA / JSON / Cloudflare) + mapping champs + warnings ; étape 2 = confirm
- **[Dépendances]** —
- **[User story]** En tant qu'utilisateur, je veux voir un preview de mes logs avant ingestion pour vérifier que le format est bien détecté
- **[Use cases répondus]** N/A (hygiène) + adoption (réduit l'abandon)
- **[Concurrent qui le fait]** SF LFA oui (preview + mapping manuel) ; Botify oui (mais via support technique) ; SEOlyzer oui
- **[Différenciation possible]** Auto-détection 6+ formats (Apache, Nginx, Cloudflare, IIS W3C, JSON ndjson, S3 access logs) avec confiance %
- **[Acceptance criteria fonctionnels]**
  - 6+ formats détectés automatiquement
  - Preview montre 10 lignes parsées avec colonnes
  - Erreurs de parsing affichées (ligne X : tz manquante)
  - Bouton "Mapping manuel" pour overrides
  - Refus si >2GB avec message clair
- **[Risques produit]** Format custom non reconnu → fallback éditeur regex pattern

### T-M-05
- **[Titre]** Normalisation timezone universelle (parser Apache fix)
- **[Phase]** 0
- **[Effort]** 1j
- **[Endpoints backend nécessaires]** Tous les endpoints retournant des timestamps : ajouter param `?tz=Europe/Paris` (default UTC) ; storage en UTC strict
- **[Composants frontend nécessaires]** Settings user `timezone_preference` ; toutes les dates affichées via formatter respectant cette préférence ; tooltip "UTC offset"
- **[Dépendances]** T-B-03 (fix parser Apache tz)
- **[User story]** En tant que consultant SEO France, je veux voir mes timelines en CET/CEST sans calcul mental
- **[Use cases répondus]** Prérequis use cases #1, #6, #9, #19 (toute timeline)
- **[Concurrent qui le fait]** Botify oui (timezone projet) ; OnCrawl oui ; SF LFA oui ; SEOlyzer non (UTC only)
- **[Différenciation possible]** Détection auto tz du serveur source via header logs + suggestion
- **[Acceptance criteria fonctionnels]**
  - Tous les timestamps stockés en UTC
  - User peut changer tz globalement
  - Timelines re-rendent en <100ms
  - Export CSV inclut tz dans header
- **[Risques produit]** DST bugs → tests unitaires sur passages heure été/hiver

### T-M-06
- **[Titre]** Bot verifier renforcé : FCrDNS Bing/Yandex/Anthropic + refresh IP ranges automatique
- **[Phase]** 0
- **[Effort]** 3j
- **[Endpoints backend nécessaires]** Cron `refresh_bot_ip_ranges` (24h) qui pull goog.json, bingbot.json, yandex DNS, openai bots.json, anthropic ranges, perplexity ; `GET /bots/registry` (liste verified bots + last_updated) ; `POST /sessions/{id}/reverify-bots`
- **[Composants frontend nécessaires]** Page `/admin/bots-registry` (liste 35+ bots, méthode verif, last refresh, IP count) ; bouton "Reverify session" ; badge "Verified via FCrDNS" / "Verified via IP range" / "User-Agent only"
- **[Dépendances]** T-B-04 (refacto bot_verifier)
- **[User story]** En tant que consultant SEO, je veux que la verification des bots soit systématiquement à jour pour ne pas confondre spoof et nouveau range officiel
- **[Use cases répondus]** #4 (spoofs Googlebot), #12 (verified vs unverified)
- **[Concurrent qui le fait]** Botify oui (verif quotidienne) ; OnCrawl oui ; SF LFA partiel (Googlebot only via FCrDNS) ; SEOlyzer non documenté
- **[Différenciation possible]** Seul outil OSS avec FCrDNS pour Bing/Yandex/Anthropic + IP range pour OpenAI/Perplexity/CCBot
- **[Acceptance criteria fonctionnels]**
  - 35+ bots avec méthode de verif documentée
  - Refresh quotidien automatique avec log
  - Reverify session re-classifie tous les hits
  - Spoof rate affiché par bot
  - Faux positifs <1% sur dataset test
- **[Risques produit]** Latence FCrDNS DNS lookups → cache Redis 7j par IP

### T-M-07
- **[Titre]** Classification bots IA exhaustive et documentée
- **[Phase]** 0
- **[Effort]** 2j
- **[Endpoints backend nécessaires]** `GET /bots/registry?category=ai_generative` retourne 12+ bots IA classés en 4 sous-catégories (search bot IA / training bot IA / live fetch user-triggered / agent autonome) ; chaque bot a `purpose`, `respects_robots_txt`, `opt_out_directive`, `documented_url`
- **[Composants frontend nécessaires]** Page `/docs/ai-bots-registry` (rendu lisible Markdown) ; tooltip dans toutes les UI bot avec sous-catégorie + opt-out info
- **[Dépendances]** T-M-06
- **[User story]** En tant que consultant GEO, je veux comprendre la différence entre GPTBot (training) et ChatGPT-User (live fetch user) pour conseiller mes clients
- **[Use cases répondus]** #5, #6, #8, #20
- **[Concurrent qui le fait]** Aucun (différenciateur unique)
- **[Différenciation possible]** Doc maintenue OSS = référence du marché ; PR communauté pour ajouter nouveaux bots
- **[Acceptance criteria fonctionnels]**
  - 12+ bots IA classifiés
  - Doc explique opt-out directive par bot
  - Sous-catégories utilisables comme filtre
  - Update mensuelle par cron + alerte si nouveau bot détecté en logs
- **[Risques produit]** Désinformation si mauvaise classification → sources officielles obligatoires + revue communauté

---

## Phase 1 — Parité Screaming Frog LFA (score 13/20)

### T-M-08
- **[Titre]** Implémenter croisement sitemap.xml (parser robots.txt + sitemap-index récursif)
- **[Phase]** 1
- **[Effort]** 4j
- **[Endpoints backend nécessaires]** `POST /sessions/{id}/sitemap` body `{sitemap_url|robots_url|file}` (parse récursif sitemap-index) ; `GET /sessions/{id}/sitemap/coverage` retourne `{in_sitemap_in_logs, in_sitemap_not_in_logs, in_logs_not_in_sitemap, totals}` ; `GET /sessions/{id}/sitemap/orphans` (paginated)
- **[Composants frontend nécessaires]** Page `/sessions/[id]/sitemap` avec 4 cartes KPIs + Venn diagram + 3 tables (orphans logs, orphans sitemap, intersection) + filtres + export CSV
- **[Dépendances]** T-B-08, T-F-08
- **[User story]** En tant que consultant SEO, je veux savoir quelles URLs de mon sitemap Googlebot n'a jamais visitées et inversement, pour identifier les problèmes d'indexation
- **[Use cases répondus]** #10 (URLs sitemap jamais crawlées), #2 (waste budget si URLs hors sitemap)
- **[Concurrent qui le fait]** Botify oui (sitemap intelligence) ; OnCrawl oui ; SF LFA oui (basique) ; JetOctopus oui ; SEOlyzer non
- **[Différenciation possible]** Support sitemap-index + sitemap.xml.gz + multi-sitemap (un par hreflang) + diff par session pour suivre évolution sitemap
- **[Acceptance criteria fonctionnels]**
  - Parser supporte sitemap.xml, sitemapindex, .gz, news, image, video sitemaps
  - Récursion infinie protégée (max 50 sub-sitemaps)
  - Venn diagram interactif (clic sur zone → table filtrée)
  - Export CSV des 3 catégories
  - Re-fetch sitemap on-demand
- **[Risques produit]** Sitemaps géants (Amazon-like 50M URLs) → streaming parser + paginate côté client

### T-M-09
- **[Titre]** Filtres URL pattern (regex/glob/sections) avec UI builder
- **[Phase]** 1
- **[Effort]** 3j
- **[Endpoints backend nécessaires]** Tous les endpoints analytics acceptent `?url_pattern=<regex>&url_glob=<glob>&url_section=<prefix>` cumulables ; `GET /sessions/{id}/url-sections` retourne sections détectées auto (`/produits/`, `/blog/`, `/category/`)
- **[Composants frontend nécessaires]** `UrlPatternBuilder` (composant réutilisable) avec 3 modes (Section dropdown / Glob input / Regex input avec test live) ; barre filtres globale persistante par session ; chips visuels actifs avec X
- **[Dépendances]** T-B-09
- **[User story]** En tant que consultant, je veux filtrer toute mon analyse sur `/produits/*` pour isoler le crawl de mes pages produit
- **[Use cases répondus]** #3 (produits vs catégories), #7 (patterns ignorés), #16 (top templates)
- **[Concurrent qui le fait]** Botify oui (URL groups) ; OnCrawl oui ; SF LFA oui (basique) ; JetOctopus oui ; SEOlyzer partiel
- **[Différenciation possible]** Test regex live avec preview matches + auto-suggest sections détectées par fréquence
- **[Acceptance criteria fonctionnels]**
  - 3 modes filtre fonctionnels
  - Filtre persiste à travers les onglets
  - Performance <500ms sur 10M hits
  - Sauvegarde du filtre en preset (cf T-M-15)
  - Combinable avec filtres bot/date
- **[Risques produit]** Regex catastrophique (ReDoS) → timeout 100ms côté backend + validation pattern

### T-M-10
- **[Titre]** Status codes timeline + filtre par status range
- **[Phase]** 1
- **[Effort]** 2j
- **[Endpoints backend nécessaires]** `GET /sessions/{id}/status-timeline?bucket=hour|day&status_class=2xx,3xx,4xx,5xx` retourne séries temporelles ; `GET /sessions/{id}/top-urls?status=5xx`
- **[Composants frontend nécessaires]** `StatusCodesTimeline` (stacked area chart 2xx/3xx/4xx/5xx) avec brush selector + click → drill-down table URLs concernées
- **[Dépendances]** T-B-10
- **[User story]** En tant que lead SEO, je veux voir un pic de 5xx sur la timeline pour identifier le moment d'un incident serveur
- **[Use cases répondus]** Prérequis alerting #19 (impact release) ; identification incidents
- **[Concurrent qui le fait]** Botify oui ; OnCrawl oui ; SF LFA oui (basique) ; JetOctopus oui ; SEOlyzer oui
- **[Différenciation possible]** Brush + drill-down 1-clic vers URLs incriminées
- **[Acceptance criteria fonctionnels]**
  - Stacked area 2xx/3xx/4xx/5xx
  - Brush selector zoome la timeline
  - Click classe → table URLs filtrée
  - Toggle absolute/percent
  - Export PNG du chart + CSV data
- **[Risques produit]** —

### T-M-11
- **[Titre]** Comparaison de périodes (avant/après migration)
- **[Phase]** 1
- **[Effort]** 5j
- **[Endpoints backend nécessaires]** `POST /sessions/{id}/compare/periods` body `{period_a: {start, end}, period_b: {start, end}, dimensions: ["status_class","bot","url_pattern"]}` retourne deltas par dimension + significativité ; `GET /sessions/{id}/compare/diff?period_a=&period_b=` (URLs apparues/disparues)
- **[Composants frontend nécessaires]** Page `/sessions/[id]/compare` avec 2 date pickers (period A vs B) + tableau dimensions × deltas + heatmap diff URL × delta hits + sparklines avant/après
- **[Dépendances]** T-B-11
- **[User story]** En tant que consultant, je veux comparer le crawl Googlebot avant et après la migration du 17/04 pour mesurer l'impact
- **[Use cases répondus]** #9 (impact migration), #19 (impact release)
- **[Concurrent qui le fait]** Botify oui (Compare module) ; OnCrawl oui ; SF LFA non ; JetOctopus oui ; SEOlyzer non
- **[Différenciation possible]** DuckDB permet comparaison instantanée même sur 100M hits ; signaling stat (delta significatif vs bruit)
- **[Acceptance criteria fonctionnels]**
  - User sélectionne 2 périodes
  - Tableau montre deltas par dimension (% + abs)
  - Diff URLs apparues/disparues
  - Sparklines visuelles A vs B
  - Export rapport comparatif PDF/CSV
- **[Risques produit]** Confusion avec comparaison de sessions (T-M-30) → onglets distincts + tooltip pédagogique

### T-M-12
- **[Titre]** Export CSV/Excel partout (`?format=csv|xlsx|json`)
- **[Phase]** 1
- **[Effort]** 2j
- **[Endpoints backend nécessaires]** Tous les endpoints listings acceptent `?format=csv|xlsx|json` ; streaming CSV pour gros volumes ; sheets export via Google Sheets API (T-M-44)
- **[Composants frontend nécessaires]** Bouton "Export" dropdown (CSV / Excel / JSON / Google Sheets) sur chaque table + chaque chart (PNG/SVG)
- **[Dépendances]** —
- **[User story]** En tant que consultant, je veux exporter en CSV mes top URLs en waste pour les coller dans mon rapport client
- **[Use cases répondus]** Tous (livrable client)
- **[Concurrent qui le fait]** SF LFA oui (CSV/Excel) ; Botify oui ; OnCrawl oui ; JetOctopus oui ; SEOlyzer oui
- **[Différenciation possible]** Streaming pour 1M+ rows sans crash + Google Sheets direct (rare en OSS)
- **[Acceptance criteria fonctionnels]**
  - Tous les listings exportables
  - CSV streaming sans timeout
  - Excel avec formatage (headers gras, freeze pane)
  - Limite 10M rows
  - Header inclut filtres appliqués + tz
- **[Risques produit]** —

### T-M-13
- **[Titre]** Top URLs sans limite + table virtualisée
- **[Phase]** 1
- **[Effort]** 2j
- **[Endpoints backend nécessaires]** `GET /sessions/{id}/top-urls?limit=&offset=&sort=hits|bytes|avg_response_time` (default limit 50, max 10000) ; cursor pagination
- **[Composants frontend nécessaires]** `VirtualizedTable` (react-window) avec colonnes triables, sélection multi-rows, action bar (Export sélection / Add to filter)
- **[Dépendances]** T-F-13
- **[User story]** En tant que consultant, je veux scroller toutes mes URLs (pas juste top 100) pour faire une analyse exhaustive
- **[Use cases répondus]** #2, #3, #7, #16
- **[Concurrent qui le fait]** Botify oui (full pagination) ; SF LFA oui (table desktop native) ; SEOlyzer non (limit 1000)
- **[Différenciation possible]** Virtualisation browser + sélection multi pour actions groupées
- **[Acceptance criteria fonctionnels]**
  - Scroll fluide jusqu'à 10k rows
  - Tri serveur sur 3+ colonnes
  - Multi-select avec actions
  - Recherche dans la table en temps réel
- **[Risques produit]** Perf navigateur sur 10k → window virtualization obligatoire

### T-M-14
- **[Titre]** Exposer tous les 17 endpoints existants dans l'UI (audit gaps)
- **[Phase]** 1
- **[Effort]** 3j
- **[Endpoints backend nécessaires]** Aucun nouveau (audit + wiring UI) ; documenter coverage 17/17
- **[Composants frontend nécessaires]** Pages dédiées pour chaque endpoint manquant (`/sessions/[id]/frequency`, `/sessions/[id]/waste`, `/sessions/[id]/bots`, etc.) ; navigation tabs cohérente
- **[Dépendances]** T-F-14
- **[User story]** En tant qu'utilisateur, je veux accéder à toutes les analyses disponibles (pas juste 7/17)
- **[Use cases répondus]** Tous (parité interne)
- **[Concurrent qui le fait]** Tous
- **[Différenciation possible]** Information architecture pensée use cases (pas pensée endpoints)
- **[Acceptance criteria fonctionnels]**
  - 17/17 endpoints exposés
  - Audit doc à jour
  - Navigation cohérente (tabs)
  - Aucune feature backend "morte" en prod
- **[Risques produit]** —

### T-M-15
- **[Titre]** Vues sauvegardées (presets d'analyse)
- **[Phase]** 1
- **[Effort]** 2.5j
- **[Endpoints backend nécessaires]** `POST /sessions/{id}/saved-views` body `{name, filters, dimensions, sort}` ; `GET /sessions/{id}/saved-views` ; `DELETE /sessions/{id}/saved-views/{view_id}` ; option `is_global` (réutilisable cross-session)
- **[Composants frontend nécessaires]** Bouton "Sauvegarder cette vue" sur chaque page filtrée + dropdown "Mes vues" + page `/views` listing global
- **[Dépendances]** T-B-15
- **[User story]** En tant que consultant agence, je veux sauvegarder ma checklist d'analyse "Audit crawl initial" et la rejouer sur chaque nouveau client
- **[Use cases répondus]** Productivité agence
- **[Concurrent qui le fait]** Botify oui (saved reports) ; OnCrawl oui (templates) ; SF LFA non ; JetOctopus oui ; SEOlyzer non
- **[Différenciation possible]** Vues globales partageables JSON (export/import) + marketplace communautaire OSS (Phase 4)
- **[Acceptance criteria fonctionnels]**
  - Sauvegarde nom + filtres + sort + dimensions
  - Restoration 1-clic
  - Export JSON pour partage
  - Import JSON pour appliquer
- **[Risques produit]** Vues invalidées si schéma évolue → versioning du JSON

### T-M-16
- **[Titre]** Concept "Projets" pour grouper sessions
- **[Phase]** 1
- **[Effort]** 4j
- **[Endpoints backend nécessaires]** `POST /projects` ; `GET /projects` ; `GET /projects/{id}/sessions` ; `PATCH /sessions/{id}` body `{project_id}` ; `GET /projects/{id}/dashboard` (KPIs agrégés sessions)
- **[Composants frontend nécessaires]** Page `/projects` (liste cards), page `/projects/[id]` (dashboard agrégé + liste sessions + bouton "Nouvelle session"), navigation top-level "Projects > Sessions > Analysis"
- **[Dépendances]** T-B-16
- **[User story]** En tant que consultant agence, je veux regrouper toutes mes sessions client "Acme Corp" pour suivre l'évolution dans le temps
- **[Use cases répondus]** Préreq #9, #19 (comparaison cross-sessions) + organisation
- **[Concurrent qui le fait]** Botify (workspaces+projects) ; OnCrawl (projects) ; SF LFA non (1 fichier = 1 analyse) ; SEOlyzer (sites)
- **[Différenciation possible]** Projets cross-domain (utile pour groupes multi-marques) + héritage config sitemap/robots/timezone du projet
- **[Acceptance criteria fonctionnels]**
  - User crée projet avec name + target_url
  - Sessions assignables au projet
  - Dashboard projet agrège KPIs
  - Filtre cross-sessions par projet
- **[Risques produit]** Confusion avec projets `audit-seo` → naming distinct + import depuis audit-seo possible (T-M-44)

### T-M-17
- **[Titre]** Heatmap crawl par heure × jour de semaine
- **[Phase]** 1
- **[Effort]** 1.5j
- **[Endpoints backend nécessaires]** `GET /sessions/{id}/crawl-heatmap?bot=googlebot&tz=` retourne matrice 24×7
- **[Composants frontend nécessaires]** `CrawlHeatmap` (D3 ou recharts) avec tooltip "Lundi 14h : 1234 hits"
- **[Dépendances]** T-M-05 (tz)
- **[User story]** En tant que SEO, je veux voir quand Googlebot crawle le plus pour planifier mes déploiements hors fenêtre
- **[Use cases répondus]** Optimisation planning + analyse comportement bot
- **[Concurrent qui le fait]** Botify oui ; OnCrawl partiel ; SF LFA non ; JetOctopus oui
- **[Différenciation possible]** Toggle bot (overlay Googlebot vs GPTBot) — voir si comportement temporel diffère
- **[Acceptance criteria fonctionnels]**
  - Matrice 24×7 colorée
  - Tooltip détaillé
  - Switch bot
  - Tz respectée
- **[Risques produit]** —

### T-M-18
- **[Titre]** Documentation use cases SEO (in-app help)
- **[Phase]** 1
- **[Effort]** 5j
- **[Endpoints backend nécessaires]** `GET /docs/use-cases` (CMS markdown bundled)
- **[Composants frontend nécessaires]** Drawer help contextuel "Comment répondre à : Googlebot crawle-t-il mes nouvelles pages ?" sur chaque page ; section /docs avec recettes
- **[Dépendances]** T-F-18
- **[User story]** En tant que junior SEO, je veux des recettes prêtes à l'emploi pour répondre aux questions classiques
- **[Use cases répondus]** Tous (méta : pédagogie)
- **[Concurrent qui le fait]** Botify oui (academy) ; OnCrawl oui ; SF LFA partiel ; SEOlyzer non
- **[Différenciation possible]** Recettes ouvertes communauté (PR GitHub)
- **[Acceptance criteria fonctionnels]**
  - 20 recettes (les 20 use cases)
  - Drawer contextuel
  - Recherche dans help
- **[Risques produit]** Doc périmée → CI vérifie que recettes mentionnent endpoints existants

---

## Phase 2 — Parité Botify/OnCrawl entreprise (score 17/20)

### T-M-19
- **[Titre]** Time-to-discover des nouvelles URLs
- **[Phase]** 2
- **[Effort]** 3j
- **[Endpoints backend nécessaires]** `GET /sessions/{id}/time-to-discover?bot=googlebot&since=` retourne `{url, first_seen_at, time_to_discover_hours, source: "sitemap|inlink|none"}` ; `GET /sessions/{id}/discovery-funnel` agrégat (24h, 7j, 30j, jamais)
- **[Composants frontend nécessaires]** Page `/sessions/[id]/discovery` avec funnel chart + table URLs avec time-to-discover ; filtre "non découvertes en 7j"
- **[Dépendances]** T-M-08 (sitemap), T-M-03 (dédup pour first_seen précis)
- **[User story]** En tant que SEO e-commerce, je veux savoir si mes nouvelles fiches produit sont crawlées par Googlebot dans les 7 jours
- **[Use cases répondus]** #1 (Googlebot crawle-t-il mes nouvelles pages dans les 7 jours)
- **[Concurrent qui le fait]** Botify oui (Discover) ; OnCrawl partiel ; SF LFA non ; JetOctopus partiel
- **[Différenciation possible]** Cross-source attribution (découverte via sitemap vs inlink vs aucune)
- **[Acceptance criteria fonctionnels]**
  - Funnel < 24h / < 7j / < 30j / jamais
  - Median time-to-discover affiché
  - Filtrable par section URL
  - Export CSV des URLs lentes
- **[Risques produit]** Définition "nouvelle URL" ambiguë → 2 modes : "premier hit dans cette session" ou "présent dans sitemap depuis date X"

### T-M-20
- **[Titre]** Croisement GSC : URLs avec impressions GSC ∩ hits Googlebot
- **[Phase]** 2
- **[Effort]** 5j
- **[Endpoints backend nécessaires]** `POST /sessions/{id}/gsc/connect` (OAuth ou import CSV) ; `GET /sessions/{id}/gsc/coverage` retourne 4 quadrants (impressions+hits / impressions sans hits / hits sans impressions / ni l'un ni l'autre) ; `GET /sessions/{id}/gsc/active-vs-inactive` (active = impressions>0)
- **[Composants frontend nécessaires]** Page `/sessions/[id]/gsc-cross` avec quadrant viz + 4 tables drill-down + scatter plot impressions × hits
- **[Dépendances]** T-B-20 (GSC connector ou CSV import)
- **[User story]** En tant que consultant SEO, je veux trouver les URLs qui génèrent des impressions GSC mais que Googlebot ne crawle plus pour les sauver
- **[Use cases répondus]** #15 (URLs GSC sans hit Googlebot = problème index)
- **[Concurrent qui le fait]** Botify oui (Botify Intelligence) ; OnCrawl oui (GSC integration) ; SF LFA partiel (Google Analytics seulement) ; JetOctopus oui ; SEOlyzer non
- **[Différenciation possible]** Mode "import CSV" pour utilisateurs sans OAuth (audits one-shot agence)
- **[Acceptance criteria fonctionnels]**
  - OAuth GSC fonctionnel
  - Import CSV alternative
  - 4 quadrants navigables
  - Scatter plot interactif
  - Insights auto ("234 URLs perdent 1.2k impressions/mois sans crawl")
- **[Risques produit]** Quota GSC API → caching 24h + délégation à audit-seo si déjà connecté

### T-M-21
- **[Titre]** Croisement crawl externe (segments par template/profondeur/profile)
- **[Phase]** 2
- **[Effort]** 4j
- **[Endpoints backend nécessaires]** `POST /sessions/{id}/crawl-data/upload` body CSV `{url, template, depth, indexable, status_code}` (compatible export `audit-seo`) ; `GET /sessions/{id}/by-template?bot=` retourne KPIs par template
- **[Composants frontend nécessaires]** Page `/sessions/[id]/segments` avec tableau templates × hits/waste/avg_resp_time + filtre par profondeur
- **[Dépendances]** T-B-21, audit-seo export endpoint
- **[User story]** En tant que consultant, je veux voir le crawl par template (PLP/PDP/blog) pour identifier le template le plus wasted
- **[Use cases répondus]** #3 (produits vs catégories), #16 (top 5 templates en waste), #2 (waste budget)
- **[Concurrent qui le fait]** Botify oui (URL groups) ; OnCrawl oui (segmentations) ; SF LFA non ; JetOctopus oui
- **[Différenciation possible]** Import direct depuis audit-seo (workflow pré-existant) + template auto-détecté par pattern
- **[Acceptance criteria fonctionnels]**
  - Import CSV crawl
  - Auto-detect template par pattern URL si pas fourni
  - Tableau pivot template × bot × KPI
  - Drill-down template → URLs
- **[Risques produit]** Schéma CSV instable → validation Pydantic stricte + versioning

### T-M-22
- **[Titre]** Alerting (Celery beat + règles UI + canaux email/Slack/webhook)
- **[Phase]** 2
- **[Effort]** 6j
- **[Endpoints backend nécessaires]** `POST /alert-rules` body `{name, scope, condition, threshold, window, channels}` ; `GET /alert-rules` ; `GET /alert-events` ; `POST /alert-rules/{id}/test` ; cron evaluator toutes les 5min
- **[Composants frontend nécessaires]** Page `/alerts` avec liste règles + builder (templates : "Drop crawl Googlebot >30% sur 24h", "Pic 5xx >5%", "Spoof spike >X/h", "Nouvelle URL non crawlée 7j", "GPTBot inactif 7j") ; page `/alerts/events` historique
- **[Dépendances]** T-B-22, T-M-10 (status timeline), T-M-19 (discovery)
- **[User story]** En tant que lead SEO in-house, je veux être alerté Slack si Googlebot drop son crawl de >30% pour réagir avant la perte de trafic
- **[Use cases répondus]** Détection proactive ; #4, #9, #19 + monitoring continu
- **[Concurrent qui le fait]** Botify oui (BotifyAlerts) ; OnCrawl oui ; JetOctopus oui ; SF LFA non ; SEOlyzer non
- **[Différenciation possible]** Templates pré-bâtis 10+ + alerte spécifique IA bots ("GPTBot a stoppé") ; webhook = intégration custom
- **[Acceptance criteria fonctionnels]**
  - 10+ templates pré-bâtis
  - Builder custom condition + threshold
  - Test manuel d'une règle
  - Channels : email, Slack, generic webhook
  - Historique events 90j
  - Snooze + acknowledge
- **[Risques produit]** Alert fatigue → throttling + grouping + snooze obligatoire

### T-M-23
- **[Titre]** Cron ingestion + delta append (S3, SFTP, Cloudflare Logpush)
- **[Phase]** 2
- **[Effort]** 5j
- **[Endpoints backend nécessaires]** `POST /sessions/{id}/ingestion-source` body `{type: s3|sftp|logpush|http, config, schedule_cron}` ; `GET /sessions/{id}/ingestion-runs` historique ; cron Celery beat tick
- **[Composants frontend nécessaires]** Page `/sessions/[id]/ingestion` avec liste sources + form add (S3 bucket+key+credentials chiffrées, SFTP host+port+key, Logpush job ID) + historique runs avec status/erreurs
- **[Dépendances]** T-B-23, T-M-03 (dédup)
- **[User story]** En tant que SEO in-house, je veux que mes logs Cloudflare soient ingérés automatiquement chaque jour sans intervention manuelle
- **[Use cases répondus]** Adoption (passe de outil one-shot à monitoring continu)
- **[Concurrent qui le fait]** Botify oui (Logpush integration) ; OnCrawl oui (S3+SFTP) ; SF LFA non ; JetOctopus oui ; SEOlyzer partiel
- **[Différenciation possible]** Cloudflare Logpush native target (rare, valeur OSS) + chiffrement credentials at-rest
- **[Acceptance criteria fonctionnels]**
  - 4 sources : S3, SFTP, Logpush, generic HTTP
  - Cron configurable (preset : hourly, daily)
  - Idempotent (dédup automatique)
  - Logs runs avec error trace
  - Credentials chiffrés Fernet
- **[Risques produit]** Credentials leak → chiffrement obligatoire + rotation key

### T-M-24
- **[Titre]** Multi-domaines / sous-domaines (1 session multi-host)
- **[Phase]** 2
- **[Effort]** 3j
- **[Endpoints backend nécessaires]** Tous endpoints acceptent `?host=www.example.com,blog.example.com` ; `GET /sessions/{id}/hosts` retourne hosts détectés
- **[Composants frontend nécessaires]** Filtre host global ; chart "crawl par host" ; auto-détection des hosts présents
- **[Dépendances]** T-B-24
- **[User story]** En tant que SEO multi-marques, je veux analyser brand1.com et brand2.com dans la même session pour comparer
- **[Use cases répondus]** Multi-marques + multi-langues sous-domaines
- **[Concurrent qui le fait]** Botify oui (multi-host) ; OnCrawl oui ; SF LFA partiel (1 fichier = 1 host) ; JetOctopus oui
- **[Différenciation possible]** Auto-détection + comparaison cross-host native
- **[Acceptance criteria fonctionnels]**
  - Hosts détectés auto
  - Filtre multi-host
  - Vue comparative hosts
- **[Risques produit]** Confusion avec multi-tenant (T-M-29) → host = data, tenant = user

### T-M-25
- **[Titre]** Annotations timeline (release markers)
- **[Phase]** 2
- **[Effort]** 2j
- **[Endpoints backend nécessaires]** `POST /sessions/{id}/annotations` body `{at, label, type: release|incident|migration|note, color}` ; `GET /sessions/{id}/annotations`
- **[Composants frontend nécessaires]** Bouton "Ajouter annotation" sur chaque timeline ; vertical line markers sur tous les charts time-series ; legend cliquable
- **[Dépendances]** T-B-25
- **[User story]** En tant que consultant, je veux marquer la date de migration "17/04 release nouveau template PDP" sur ma timeline pour tout le monde voit l'impact
- **[Use cases répondus]** #19 (impact release X)
- **[Concurrent qui le fait]** Botify oui (annotations) ; OnCrawl oui ; SF LFA non ; JetOctopus partiel
- **[Différenciation possible]** Webhook deploy → annotation auto (intégration GitHub Actions / Vercel)
- **[Acceptance criteria fonctionnels]**
  - CRUD annotations
  - Affichage sur toutes timelines
  - Webhook entrant pour auto-create
  - Couleur par type
- **[Risques produit]** —

### T-M-26
- **[Titre]** Comparaison de sessions (cross-session diff)
- **[Phase]** 2
- **[Effort]** 4j
- **[Endpoints backend nécessaires]** `POST /compare/sessions` body `{session_a, session_b, dimensions, normalize: by_day|raw}` retourne deltas
- **[Composants frontend nécessaires]** Page `/compare` avec session pickers + deltas matrix + scatter sessions × KPI
- **[Dépendances]** T-M-11
- **[User story]** En tant que consultant agence, je veux comparer la session "Acme avant migration" vs "Acme après migration" pour livrer un rapport before/after
- **[Use cases répondus]** #9, #19, comparaison clients
- **[Concurrent qui le fait]** Botify oui (Compare) ; OnCrawl oui ; SF LFA non ; JetOctopus partiel
- **[Différenciation possible]** Normalisation par durée (sessions de longueurs différentes comparables)
- **[Acceptance criteria fonctionnels]**
  - 2 sessions sélectionnables
  - Normalisation auto si durées différentes
  - Diff dimensions multiples
  - Export rapport comparatif
- **[Risques produit]** Sessions incomparables (formats différents) → warning explicite

### T-M-27
- **[Titre]** RBAC (rôles : admin / editor / viewer) + audit log
- **[Phase]** 2
- **[Effort]** 5j
- **[Endpoints backend nécessaires]** `POST /users` ; `POST /users/{id}/roles` ; middleware permission par endpoint ; `GET /audit-log` (qui a fait quoi quand)
- **[Composants frontend nécessaires]** Page `/admin/users` ; page `/admin/audit-log` ; UI désactivée si user n'a pas le rôle
- **[Dépendances]** T-B-27 (auth de base)
- **[User story]** En tant qu'admin agence, je veux donner accès viewer à mon client sans qu'il puisse supprimer ses sessions
- **[Use cases répondus]** Multi-tenant agence + compliance
- **[Concurrent qui le fait]** Botify oui (workspaces+roles) ; OnCrawl oui ; SF LFA non (single-user desktop) ; JetOctopus oui
- **[Différenciation possible]** Audit log immuable export-able pour compliance
- **[Acceptance criteria fonctionnels]**
  - 3 rôles min
  - Permission par endpoint
  - Audit log toutes mutations
  - Export audit log CSV
- **[Risques produit]** Complexité onboarding solo → mode "no auth" disponible self-hosted single-user

### T-M-28
- **[Titre]** API publique documentée (OpenAPI) + rate limiting
- **[Phase]** 2
- **[Effort]** 3j
- **[Endpoints backend nécessaires]** Toutes routes documentées OpenAPI 3.1 avec exemples ; `POST /api-keys` ; rate limit 100 req/min par key
- **[Composants frontend nécessaires]** Page `/api-keys` ; lien `/docs` (Swagger UI ou Redoc) ; section "API" dans help
- **[Dépendances]** T-B-28 (typage stricte responses)
- **[User story]** En tant que dev SEO, je veux scripter mes analyses récurrentes via l'API
- **[Use cases répondus]** Adoption developer + intégrations
- **[Concurrent qui le fait]** Botify oui (BQL API) ; OnCrawl oui ; SF LFA non ; JetOctopus oui
- **[Différenciation possible]** OpenAPI auto-généré + SDK Python (T-M-46) ; doc OSS = visible ; pas de BQL barrier
- **[Acceptance criteria fonctionnels]**
  - 100% endpoints documentés OpenAPI
  - Auth par API key
  - Rate limit 100/min
  - Exemples curl par endpoint
- **[Risques produit]** Breaking changes → versioning `/v1/`

### T-M-29
- **[Titre]** Multi-tenancy (workspaces isolés)
- **[Phase]** 2
- **[Effort]** 6j
- **[Endpoints backend nécessaires]** `POST /workspaces` ; tous endpoints scopés `workspace_id` ; isolation row-level (DuckDB partitioning par workspace)
- **[Composants frontend nécessaires]** Workspace switcher header ; page `/workspaces` ; invitation membres
- **[Dépendances]** T-M-27, T-B-29
- **[User story]** En tant qu'agence, je veux 1 workspace par client, isolés, avec mon équipe partagée
- **[Use cases répondus]** Adoption agence (besoin n°1 vs single-tenant)
- **[Concurrent qui le fait]** Botify oui ; OnCrawl oui ; SF LFA non ; JetOctopus oui ; SEOlyzer partiel
- **[Différenciation possible]** Mode self-hosted reste single-tenant simple ; multi-tenant = mode SaaS optionnel
- **[Acceptance criteria fonctionnels]**
  - Workspaces isolés data
  - Membres par workspace + rôles
  - Switcher UI
  - Mode mono-workspace désactivable pour self-host
- **[Risques produit]** Complexité explosive → feature flag `MULTI_TENANT_ENABLED`

### T-M-30
- **[Titre]** Webhooks sortants Slack/email/generic
- **[Phase]** 2
- **[Effort]** 2j
- **[Endpoints backend nécessaires]** `POST /webhooks` ; events catalog (`alert.fired`, `ingestion.completed`, `session.purged`, `compare.report_ready`)
- **[Composants frontend nécessaires]** Page `/webhooks` CRUD ; doc event catalog
- **[Dépendances]** T-M-22
- **[User story]** En tant que dev, je veux brancher l'alerting sur mon Slack équipe
- **[Use cases répondus]** Préreq T-M-22 + intégration
- **[Concurrent qui le fait]** Botify oui ; OnCrawl oui (Zapier) ; SF LFA non
- **[Différenciation possible]** Event catalog ouvert + signature HMAC
- **[Acceptance criteria fonctionnels]**
  - 10+ events catalogués
  - HMAC signature
  - Retry exponentiel 3x
  - Dead letter UI
- **[Risques produit]** —

---

## Phase 3 — Différenciation IA bots (USP, score 18.5/20)

### T-M-31
- **[Titre]** Page `/ai-bots` (4 onglets Coverage / Compliance / Trends / Spoofs)
- **[Phase]** 3
- **[Effort]** 2j
- **[Endpoints backend nécessaires]** Aucun (composition des endpoints T-M-32/33/34/35)
- **[Composants frontend nécessaires]** Page `/sessions/[id]/ai-bots` avec 4 tabs ; KPI hero "GEO Score : 67/100" ; legend bots IA détectés
- **[Dépendances]** T-M-32, T-M-33, T-M-34, T-M-35
- **[User story]** En tant que GEO strategist, je veux un dashboard dédié bots IA pour piloter ma visibilité IA générative
- **[Use cases répondus]** #5, #6, #8, #20 (méta)
- **[Concurrent qui le fait]** **AUCUN** (différenciateur unique marché)
- **[Différenciation possible]** Premier outil OSS et commercial avec dashboard dédié IA bots
- **[Acceptance criteria fonctionnels]**
  - 4 tabs accessibles
  - KPI GEO Score hero
  - Tooltip pédagogique sur chaque bot
- **[Risques produit]** Concept "GEO Score" non standard marché → définir publiquement la formule

### T-M-32
- **[Titre]** Endpoint `/ai-bots/coverage` (% contenu crawlé par chaque bot IA)
- **[Phase]** 3
- **[Effort]** 3j
- **[Endpoints backend nécessaires]** `GET /sessions/{id}/ai-bots/coverage?sitemap_url=` retourne `{bot, urls_crawled, sitemap_total, coverage_pct, sample_uncrawled}`
- **[Composants frontend nécessaires]** Tab "Coverage" avec bar chart bots × coverage% + table drill-down + recommandations ("ChatGPT-User n'a jamais visité /produits/, vérifier robots.txt")
- **[Dépendances]** T-M-08 (sitemap), T-M-07 (registry IA)
- **[User story]** En tant que GEO strategist, je veux savoir quel % de mon site est connu par GPTBot, Claude, Perplexity
- **[Use cases répondus]** #5, #6, #20
- **[Concurrent qui le fait]** Aucun
- **[Différenciation possible]** Première source publique de coverage stats par bot IA
- **[Acceptance criteria fonctionnels]**
  - Coverage % par bot IA (12+)
  - Drill-down URLs uncrawled
  - Recommandations actionnables auto-générées
  - Export coverage report
- **[Risques produit]** Sites avec petit trafic IA → seuil signal/noise

### T-M-33
- **[Titre]** Endpoint `/ai-bots/compliance` (robots.txt vs hits IA détectés)
- **[Phase]** 3
- **[Effort]** 3j
- **[Endpoints backend nécessaires]** `GET /sessions/{id}/ai-bots/compliance?robots_url=` retourne `{bot, opt_out: true|false, hits_after_opt_out, compliance_status: "compliant|violating|unknown"}`
- **[Composants frontend nécessaires]** Tab "Compliance" avec tableau bots × directive robots × hits × verdict + alerte "GPTBot continue de crawler malgré disallow"
- **[Dépendances]** T-M-08, T-M-07
- **[User story]** En tant que content owner, je veux vérifier que GPTBot respecte mon opt-out via robots.txt
- **[Use cases répondus]** #8 (opt-out IA bots respecté ?)
- **[Concurrent qui le fait]** **AUCUN**
- **[Différenciation possible]** Premier outil de monitoring compliance IA bots — sujet brûlant 2026 (loi UE AI Act, lawsuits NYT vs OpenAI)
- **[Acceptance criteria fonctionnels]**
  - Parser robots.txt directives par bot
  - Détection hits post-opt-out (avec date opt-out)
  - Verdict 3 états
  - Export rapport légal compliance
- **[Risques produit]** Faux positifs (cache robots.txt côté bot) → tolérance 7j post-update + warning

### T-M-34
- **[Titre]** Endpoint `/ai-bots/trends` (timeline GEO/AEO crawl)
- **[Phase]** 3
- **[Effort]** 2j
- **[Endpoints backend nécessaires]** `GET /sessions/{id}/ai-bots/trends?bucket=day` retourne séries temporelles par bot
- **[Composants frontend nécessaires]** Tab "Trends" avec line chart bots × hits/jour + brush selector + comparaison vs Googlebot
- **[Dépendances]** T-M-32
- **[User story]** En tant que GEO strategist, je veux voir l'évolution mensuelle du crawl GPTBot pour mesurer ma traction GEO
- **[Use cases répondus]** #5, #20
- **[Concurrent qui le fait]** Aucun outil dédié
- **[Différenciation possible]** Vision long-terme bots IA = première source de données macro
- **[Acceptance criteria fonctionnels]**
  - Timeline 12+ bots IA
  - Comparaison overlay vs Googlebot
  - Annotations release supportées
- **[Risques produit]** —

### T-M-35
- **[Titre]** "Spoof radar" dédié IA bots
- **[Phase]** 3
- **[Effort]** 2j
- **[Endpoints backend nécessaires]** `GET /sessions/{id}/ai-bots/spoofs` retourne hits prétendant être bot IA mais non vérifiés
- **[Composants frontend nécessaires]** Tab "Spoofs" avec liste IPs + UA + verdict + carte géo
- **[Dépendances]** T-M-06
- **[User story]** En tant que SEO, je veux détecter les faux ChatGPT-User pour bloquer les scrapers
- **[Use cases répondus]** Adjacent #4 (spoofs Googlebot) étendu IA
- **[Concurrent qui le fait]** Aucun (pour bots IA)
- **[Différenciation possible]** Premier outil de spoof detection IA bots
- **[Acceptance criteria fonctionnels]**
  - Spoof rate par bot IA
  - Liste IPs + ASN
  - Export pour blocklist firewall
- **[Risques produit]** Bots IA sans liste IP officielle (Anthropic ranges récents) → mark "unverifiable"

### T-M-36
- **[Titre]** GEO Score (formule publique + benchmark)
- **[Phase]** 3
- **[Effort]** 3j
- **[Endpoints backend nécessaires]** `GET /sessions/{id}/ai-bots/geo-score` retourne score 0-100 + composantes (coverage, frequency, diversity, compliance) ; `GET /benchmarks/geo-score?industry=` (anonymisé)
- **[Composants frontend nécessaires]** Hero score sur `/ai-bots` ; détail composantes ; comparaison percentile industrie
- **[Dépendances]** T-M-32, T-M-33, T-M-34
- **[User story]** En tant que GEO strategist, je veux un score synthétique pour reporter ma performance GEO au C-level
- **[Use cases répondus]** #20
- **[Concurrent qui le fait]** Aucun
- **[Différenciation possible]** Devenir LE standard de scoring GEO (publier whitepaper formule)
- **[Acceptance criteria fonctionnels]**
  - Score 0-100 calculé
  - Composantes détaillées
  - Benchmark percentile (telemetry opt-in)
  - Doc formule publique
- **[Risques produit]** Score arbitraire → calibration via dataset 1000+ sites + revue publique

### T-M-37
- **[Titre]** Recommandations actionnables IA bots (insights engine)
- **[Phase]** 3
- **[Effort]** 4j
- **[Endpoints backend nécessaires]** `GET /sessions/{id}/ai-bots/insights` retourne liste insights typés (`coverage_gap`, `compliance_violation`, `opportunity_section`, `competitor_advantage`)
- **[Composants frontend nécessaires]** Section "Recommandations" sur `/ai-bots` ; cards actionnables avec niveau priorité
- **[Dépendances]** T-M-32, T-M-33
- **[User story]** En tant que SEO non-expert IA, je veux des recommandations claires plutôt que des données brutes
- **[Use cases répondus]** #5, #6, #8, #20
- **[Concurrent qui le fait]** Aucun pour IA bots ; pattern inspiré audit-seo InsightEngine
- **[Différenciation possible]** Réutilise architecture insights audit-seo (pattern + impact + narrative LLM)
- **[Acceptance criteria fonctionnels]**
  - 6+ patterns insights IA
  - Priorité severity
  - Narrative claire (avec ou sans LLM)
  - Lien vers preuve (URLs concernées)
- **[Risques produit]** Insights génériques → patterns spécifiques IA (pas génériques SEO)

### T-M-38
- **[Titre]** Sous-classification fine bots IA (search vs training vs live fetch vs agent)
- **[Phase]** 3
- **[Effort]** 3j
- **[Endpoints backend nécessaires]** Tous endpoints `?ai_subcategory=search|training|live_fetch|agent` ; registry T-M-07 enrichi
- **[Composants frontend nécessaires]** Filtre subcategory ; legend chart par sous-cat ; doc explicative
- **[Dépendances]** T-M-07
- **[User story]** En tant que GEO strategist, je veux différencier les training crawlers (pour LLM dataset) des live fetch (pour réponse user) car les implications sont différentes
- **[Use cases répondus]** #5, #6, #8 (compréhension fine)
- **[Concurrent qui le fait]** Aucun
- **[Différenciation possible]** Pédagogie marché + standard de fait
- **[Acceptance criteria fonctionnels]**
  - 4 subcategories
  - Filtre fonctionnel partout
  - Doc maintenue
- **[Risques produit]** Bots polyvalents (GPTBot fait training + ?) → tag multiple + doc nuance

---

## Phase 4 — Productisation OSS + écosystème (score 19/20 + traction)

### T-M-39
- **[Titre]** License AGPL-3.0 + LICENSE/CONTRIBUTING/CODE_OF_CONDUCT/SECURITY
- **[Phase]** 4
- **[Effort]** 1.5j
- **[Endpoints backend nécessaires]** —
- **[Composants frontend nécessaires]** Page `/about/license` ; footer link
- **[Dépendances]** —
- **[User story]** En tant que dev OSS, je veux comprendre la license et comment contribuer
- **[Use cases répondus]** Adoption OSS
- **[Concurrent qui le fait]** GoAccess (MIT) ; pas d'autre OSS sérieux dans le segment
- **[Différenciation possible]** AGPL-3.0 = même stratégie qu'audit-seo, garde OSS sain face aux clones SaaS
- **[Acceptance criteria fonctionnels]**
  - LICENSE AGPL-3.0
  - CONTRIBUTING détaillé
  - CODE_OF_CONDUCT (Contributor Covenant)
  - SECURITY.md (vuln disclosure process)
- **[Risques produit]** AGPL refuse certains adopteurs corporate → doc claire + offre commercial open core (T-M-48)

### T-M-40
- **[Titre]** Documentation complète (getting-started, API reference, comparatif marché, recettes use cases)
- **[Phase]** 4
- **[Effort]** 6j
- **[Endpoints backend nécessaires]** —
- **[Composants frontend nécessaires]** Site doc séparé (Docusaurus ou Mintlify) ; sections Getting Started, API Reference (auto OpenAPI), Use Cases (les 20), Comparatif marché, Self-hosting guide
- **[Dépendances]** T-M-28
- **[User story]** En tant que prospect, je veux comprendre en 5min pourquoi adopter cet outil vs SF LFA
- **[Use cases répondus]** Adoption + sales
- **[Concurrent qui le fait]** Botify (Academy) ; OnCrawl (Help Center)
- **[Différenciation possible]** Comparatif marché honnête (avec leurs forces) + recettes use cases agence
- **[Acceptance criteria fonctionnels]**
  - Getting started < 5min Time-To-First-Insight
  - API ref auto-générée
  - 20 recettes use cases
  - Comparatif scoré
  - Self-hosting guide complet
- **[Risques produit]** Doc qui se périme → CI vérifie liens + endpoints

### T-M-41
- **[Titre]** Docker one-line + `make demo` + dataset exemple anonymisé
- **[Phase]** 4
- **[Effort]** 2j
- **[Endpoints backend nécessaires]** —
- **[Composants frontend nécessaires]** Demo data preloaded (1 session, 100k hits, 1 sitemap, GSC sample) ; bandeau "Mode démo"
- **[Dépendances]** —
- **[User story]** En tant que prospect, je veux essayer l'outil en 30 secondes sans setup
- **[Use cases répondus]** Adoption
- **[Concurrent qui le fait]** GoAccess (binaire) ; SF LFA (download) ; pas de demo cloud OSS
- **[Différenciation possible]** `docker run` + dataset anonymisé d'un vrai site = TTFV record
- **[Acceptance criteria fonctionnels]**
  - `docker run -p 3000:3000 logs-analyzer` fonctionne
  - `make demo` charge dataset
  - Premier insight visible <60s
  - Dataset anonymisé légalement clean
- **[Risques produit]** Dataset bidon = mauvaise impression → utiliser site OSS public anonymisé

### T-M-42
- **[Titre]** Intégration Slack native (alerts + commands)
- **[Phase]** 4
- **[Effort]** 3j
- **[Endpoints backend nécessaires]** `POST /integrations/slack/install` (OAuth) ; commands `/logs-analyzer status` `/logs-analyzer top-waste`
- **[Composants frontend nécessaires]** Page `/integrations/slack` install + config channel par défaut
- **[Dépendances]** T-M-22, T-M-30
- **[User story]** En tant que SEO, je veux interroger l'outil depuis Slack sans ouvrir l'UI
- **[Use cases répondus]** Adoption + workflow équipe
- **[Concurrent qui le fait]** Botify (notifications) ; OnCrawl (notifications) ; pas de slash commands
- **[Différenciation possible]** Slash commands + alertes interactives (boutons "Acknowledge")
- **[Acceptance criteria fonctionnels]**
  - OAuth Slack
  - 5+ slash commands
  - Alertes interactives
  - Multi-channel
- **[Risques produit]** Maintenance Slack API → tests CI

### T-M-43
- **[Titre]** Looker Studio template + BigQuery export
- **[Phase]** 4
- **[Effort]** 3j
- **[Endpoints backend nécessaires]** `POST /sessions/{id}/export/bigquery` body `{project_id, dataset, table, credentials}` ; cron sync optionnel
- **[Composants frontend nécessaires]** Page `/integrations/bigquery` config ; lien template Looker Studio public
- **[Dépendances]** —
- **[User story]** En tant que data analyst, je veux mes logs dans BigQuery pour les croiser avec mon GA4
- **[Use cases répondus]** Intégration data stack
- **[Concurrent qui le fait]** Botify oui (BigQuery export) ; OnCrawl partiel
- **[Différenciation possible]** Template Looker Studio public reproductible
- **[Acceptance criteria fonctionnels]**
  - Export BQ schemed
  - Sync incrémental
  - Template Looker Studio shareable
- **[Risques produit]** Coûts BQ user → estimation affichée

### T-M-44
- **[Titre]** Cloudflare Logpush native target
- **[Phase]** 4
- **[Effort]** 3j
- **[Endpoints backend nécessaires]** `POST /sessions/{id}/integrations/cloudflare-logpush` (provision job) ; webhook receiver `/integrations/cloudflare-logpush/receive`
- **[Composants frontend nécessaires]** Page `/integrations/cloudflare` config ; status job
- **[Dépendances]** T-M-23
- **[User story]** En tant qu'admin Cloudflare, je veux brancher Logpush en 3 clics vers logs-analyzer
- **[Use cases répondus]** Adoption Cloudflare users (énorme segment)
- **[Concurrent qui le fait]** Botify oui ; OnCrawl oui ; pas en OSS
- **[Différenciation possible]** Premier outil OSS Logpush native = adoption massive Cloudflare community
- **[Acceptance criteria fonctionnels]**
  - Job provision via Cloudflare API
  - Receiver webhook signed
  - Auto session config
- **[Risques produit]** —

### T-M-45
- **[Titre]** Plugin system (Python entry points : parsers / bot rules / viz)
- **[Phase]** 4
- **[Effort]** 5j
- **[Endpoints backend nécessaires]** Discovery `entry_points` au boot ; `GET /plugins` lister
- **[Composants frontend nécessaires]** Page `/plugins` (installés + marketplace registry static)
- **[Dépendances]** T-B-45
- **[User story]** En tant que dev SEO, je veux ajouter un parser custom pour mon format proprio sans fork
- **[Use cases répondus]** Extensibilité OSS
- **[Concurrent qui le fait]** Aucun (pas de plugin API en OSS SEO logs)
- **[Différenciation possible]** Premier OSS log analyzer extensible — terreau communauté
- **[Acceptance criteria fonctionnels]**
  - 3 hooks : parser, bot_rule, viz_widget
  - Doc plugin developer
  - Plugin demo (parser IIS)
  - Marketplace JSON registry
- **[Risques produit]** Sécurité plugins tiers → sandboxing + warning unsigned

### T-M-46
- **[Titre]** SDK Python officiel
- **[Phase]** 4
- **[Effort]** 3j
- **[Endpoints backend nécessaires]** —
- **[Composants frontend nécessaires]** Section doc "Python SDK"
- **[Dépendances]** T-M-28
- **[User story]** En tant que data engineer, je veux scripter mes audits via Python sans coder le HTTP
- **[Use cases répondus]** Adoption developer
- **[Concurrent qui le fait]** Botify (BQL Python) ; OnCrawl (REST manual) ; SF LFA non
- **[Différenciation possible]** SDK first-party + async + typed (pydantic)
- **[Acceptance criteria fonctionnels]**
  - PyPI publié `logs-analyzer-sdk`
  - 100% endpoints couverts
  - Async + sync
  - Tests CI vs API
- **[Risques produit]** Drift API → SDK auto-généré depuis OpenAPI

### T-M-47
- **[Titre]** Comparatif marché publié + roadmap publique
- **[Phase]** 4
- **[Effort]** 2j
- **[Endpoints backend nécessaires]** —
- **[Composants frontend nécessaires]** Page doc "Comparison" ; page "Roadmap" (GitHub Projects iframe)
- **[Dépendances]** T-M-40
- **[User story]** En tant que prospect, je veux voir honnêtement ce que l'outil ne fait PAS encore
- **[Use cases répondus]** Confiance + adoption
- **[Concurrent qui le fait]** Aucun (transparence rare)
- **[Différenciation possible]** Honnêteté = capital confiance OSS
- **[Acceptance criteria fonctionnels]**
  - Tableau comparatif scoré
  - Roadmap publique GitHub
  - Update trimestriel CI-vérifié
- **[Risques produit]** —

### T-M-48
- **[Titre]** Open Core : version Cloud managed (multi-tenant SaaS) optionnelle
- **[Phase]** 4
- **[Effort]** 7j
- **[Endpoints backend nécessaires]** Mode `MULTI_TENANT_ENABLED=true` (T-M-29) + billing (Stripe) + signup
- **[Composants frontend nécessaires]** Landing page `logs-analyzer.io` ; signup ; billing ; pricing
- **[Dépendances]** T-M-29
- **[User story]** En tant que freelance, je veux la version SaaS sans setup self-host
- **[Use cases répondus]** Monétisation + sustainability OSS
- **[Concurrent qui le fait]** Modèle Posthog / Plausible
- **[Différenciation possible]** Open core honnête : 100% features OSS + cloud = hosting+SSO+SLA
- **[Acceptance criteria fonctionnels]**
  - Signup self-serve
  - Stripe billing
  - SSO Google
  - 99.5% SLA monitoring
- **[Risques produit]** Distraction de l'OSS → équipe dédiée ou différer Q2 post-launch

---

## Dépendances inter-domaines

| Tâche M | Requiert Backend (B) | Requiert Frontend (F) |
|---|---|---|
| T-M-01 | T-B-01 (schema retention) | T-F-01 (settings panel) |
| T-M-03 | T-B-02 (table session_files) | T-F-03 (upload dialog refacto) |
| T-M-05 | T-B-03 (parser tz fix) | T-F-05 (tz formatter) |
| T-M-06 | T-B-04 (refacto bot_verifier) | T-F-06 (admin page) |
| T-M-08 | T-B-08 (sitemap parser) | T-F-08 (Venn diagram component) |
| T-M-09 | T-B-09 (filter middleware) | T-F-09 (UrlPatternBuilder component) |
| T-M-10 | T-B-10 (status timeline endpoint) | T-F-10 (StatusCodesTimeline component) |
| T-M-11 | T-B-11 (compare engine) | T-F-11 (compare page) |
| T-M-13 | — | T-F-13 (VirtualizedTable) |
| T-M-14 | — | T-F-14 (audit gaps + IA) |
| T-M-15 | T-B-15 (table saved_views) | T-F-15 (saved views drawer) |
| T-M-16 | T-B-16 (table projects) | T-F-16 (projects pages) |
| T-M-18 | — | T-F-18 (help drawer system) |
| T-M-20 | T-B-20 (GSC connector) | T-F-20 (gsc-cross page) |
| T-M-21 | T-B-21 (crawl import) | T-F-21 (segments page) |
| T-M-22 | T-B-22 (alerting engine) | T-F-22 (alerts pages) |
| T-M-23 | T-B-23 (ingestion sources) | T-F-23 (ingestion config UI) |
| T-M-24 | T-B-24 (multi-host) | T-F-24 (host filter) |
| T-M-25 | T-B-25 (annotations CRUD) | T-F-25 (timeline markers) |
| T-M-27 | T-B-27 (auth + RBAC) | T-F-27 (admin pages) |
| T-M-28 | T-B-28 (typed responses) | T-F-28 (api keys page) |
| T-M-29 | T-B-29 (multi-tenant isolation) | T-F-29 (workspace switcher) |
| T-M-31 | (composition) | T-F-31 (4-tab layout) |
| T-M-32-38 | T-B-32-38 (endpoints IA bots) | T-F-32-38 (composants viz IA) |
| T-M-45 | T-B-45 (plugin discovery) | T-F-45 (plugins page) |
| T-M-48 | T-B-48 (billing + SSO) | T-F-48 (landing + signup) |

---

## Use cases coverage matrix

| # | Use case | Tâche(s) couvrant | Phase |
|---|---|---|---|
| 1 | Googlebot crawle nouvelles pages 7j | T-M-19 | 2 |
| 2 | % budget crawl wasted | T-M-09, T-M-21 (waste endpoint existant) | 1-2 |
| 3 | Pages produit vs catégories | T-M-09, T-M-21 | 1-2 |
| 4 | Spoofs Googlebot semaine | T-M-06, T-M-22 | 0-2 |
| 5 | Fréquence bots IA | T-M-32, T-M-34 | 3 |
| 6 | GPTBot crawle nouvelles features | T-M-19, T-M-32 | 2-3 |
| 7 | Patterns URLs ignorés | T-M-09, T-M-08 | 1 |
| 8 | Opt-out GPTBot respecté | T-M-33 | 3 |
| 9 | Impact migration avant/après | T-M-11, T-M-25, T-M-26 | 1-2 |
| 10 | URLs sitemap jamais crawlées | T-M-08 | 1 |
| 11 | URLs canonicalisées hit | T-M-21 (crawl import) + filter | 2 |
| 12 | Ratio bot verified vs unverified | T-M-06, T-M-14 | 0-1 |
| 13 | Section abandonnée par Googlebot | T-M-09, T-M-19, T-M-22 | 1-2 |
| 14 | Serveur lent bots vs humains | T-M-14 (frequency endpoint) + filter | 1 |
| 15 | URLs GSC sans hit Googlebot | T-M-20 | 2 |
| 16 | Top 5 templates en waste | T-M-21 | 2 |
| 17 | Mobile-First Indexing complet | T-M-14 (bot endpoint Smartphone) + UI | 1 |
| 18 | URLs uniques découvertes/jour | T-M-19, T-M-03 | 0-2 |
| 19 | Impact crawl release X | T-M-25, T-M-11, T-M-22 | 1-2 |
| 20 | GEO score bots IA | T-M-36, T-M-32, T-M-34 | 3 |

**Coverage : 20/20 use cases ; 12/20 atteints en Phase 1 (parité SF LFA), 18/20 en Phase 2, 20/20 en Phase 3.**

---

## Roadmap critique path (parité SF LFA = Phase 0+1)

Séquence minimum pour atteindre score 13/20 (au-dessus SF LFA) :

```
Sprint 1 (sem 1-2)  : T-M-04 → T-M-05 → T-M-06 → T-M-07 (hygiène data + bots)
Sprint 2 (sem 3-4)  : T-M-08 (sitemap) + T-M-09 (filtres) — bloquant tout le reste
Sprint 3 (sem 5-6)  : T-M-10 (status timeline) + T-M-12 (export CSV) + T-M-13 (table virtualisée)
Sprint 4 (sem 7-8)  : T-M-14 (gaps UI) + T-M-11 (compare periods) + T-M-17 (heatmap)
Sprint 5 (sem 9-10) : T-M-15 (saved views) + T-M-16 (projects) + T-M-01/02/03 (rétention/dédup)
Sprint 6 (sem 11)   : T-M-18 (doc use cases) + buffer
```

**Effort critique path : 49j-dev (10-11 sem 1 dev FT, ou 5-6 sem si 2 devs FT répartis backend/frontend).**

À l'issue : score 13/20, dépasse SF LFA, livrable agence quotidien réel.

---

## Risques produit transverses

1. **Scope creep** : 48 tâches sur 5 phases = tentation de tout faire en parallèle. **Mitigation** : phases séquentielles strictes, pas de tâche P3 avant que P1 soit livrée.
2. **Sur-engineering différenciation IA** : la valeur IA bots ne se matérialise QUE si la base SEO classique est solide. **Mitigation** : Phase 1+2 avant Phase 3, jamais l'inverse.
3. **Adoption OSS sans traction** : code excellent mais 0 user. **Mitigation** : Phase 4 features (doc, demo, comparatif) lancée en parallèle Phase 2 (sem 12+) pour build community avant feature freeze.
4. **Concurrence IA bots rattrape** : Botify peut sortir un module IA bots en 6 mois. **Mitigation** : sortir Phase 3 avant fin Q3, publier whitepaper GEO Score (capital marque).
5. **AGPL bloque adoption corp** : agences/grosses boîtes refusent AGPL. **Mitigation** : T-M-48 open core SaaS contourne (ils consomment l'API, pas le code).
6. **Maintenance plugin system** : plugins tiers cassent à chaque release. **Mitigation** : versioning API plugin + tests CI marketplace + deprecation policy 6 mois.
7. **Confusion produit vs audit-seo** : "ça fait double emploi avec audit-seo ?" **Mitigation** : positionnement clair (audit-seo = audit on-site complet, logs-analyzer = log analysis spécialisé) + intégration native (T-M-21 import depuis audit-seo).

---

**Document produit pour consolidation avec roadmaps backend (T-B-XX) et frontend (T-F-XX).**
