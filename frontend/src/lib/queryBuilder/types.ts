/**
 * T-F-27 — DSL composable du QueryBuilder.
 *
 * Pourquoi un DSL frontend interne ?
 *   Le backend Phase 2 expose des query params plats (`url_glob`,
 *   `url_regex`, `bot_family`, `status_min`, `status_max`, `section`,
 *   `sort`, `page`, `per_page`). Pour permettre des filtres composés
 *   AND/OR avec opérateurs riches côté UI, on tient un arbre logique
 *   en mémoire et on le sérialise au moment de l'appel API.
 *
 *   Le sérialiseur fait un effort « best-effort » : il traduit les
 *   filtres qu'il reconnaît vers les params backend équivalents et
 *   pousse le reste dans une expansion (regex composée pour `url
 *   contains "x" OR url contains "y"` par exemple).
 *
 * Forme :
 *   QueryState
 *     ├─ groups : FilterGroup[]
 *     │    └─ combinator : "and" | "or"
 *     │       conditions : FilterCondition[]
 *     │         ├─ field    : "url" | "template" | "bot" | "status"
 *     │         │            | "depth" | "ttfb" | "hits" | "section"
 *     │         ├─ operator : "eq" | "in" | "contains" | "regex"
 *     │         │            | "gte" | "lte" | "between"
 *     │         └─ value    : string | string[] | number | [number, number]
 *     ├─ sort  : SortSpec[]
 *     └─ visibleColumns / pinnedColumns / columnSizes (delegated to T-F-28)
 *
 * Tous les helpers ici sont **purs** et **immutables**. Aucun React,
 * aucun side effect — testables en isolation.
 */

export const FILTER_FIELDS = [
  "url",
  "template",
  "bot",
  "status",
  "depth",
  "ttfb",
  "hits",
  "section",
  // Phase 6.1 (Data Explorer) — dimensions de périmètre de segment que le
  // builder visuel ne savait pas exprimer : hôte (vhost), indexabilité, et
  // filtre sur une métrique externe (expression « nom op valeur »).
  "host",
  "indexable",
  "metric",
] as const;

export type FilterField = (typeof FILTER_FIELDS)[number];

export const FILTER_OPERATORS = [
  "eq",
  "in",
  "contains",
  "regex",
  "gte",
  "lte",
  "between",
] as const;

export type FilterOperator = (typeof FILTER_OPERATORS)[number];

export type FilterValue =
  | string
  | string[]
  | number
  | [number, number]
  | null;

export interface FilterCondition {
  /** ID stable côté UI (utilisé comme React key, pas envoyé au backend). */
  id: string;
  field: FilterField;
  operator: FilterOperator;
  value: FilterValue;
}

export interface FilterGroup {
  id: string;
  combinator: "and" | "or";
  conditions: FilterCondition[];
}

export type SortDirection = "asc" | "desc";

export interface SortSpec {
  /** Champ trié (whitelist côté backend, validation au moment de la sérialisation). */
  field: string;
  direction: SortDirection;
}

export interface QueryState {
  groups: FilterGroup[];
  sort: SortSpec[];
  /** Colonnes cachées (T-F-28). */
  hiddenColumns?: string[];
  /** Colonnes pinned left/right (T-F-28). */
  pinnedColumns?: { left: string[]; right: string[] };
  /** Largeur colonnes (T-F-28). */
  columnSizes?: Record<string, number>;
  /** Pagination (T-F-32). */
  page?: number;
  perPage?: number;
}

/* ------------------------------------------------------------------ *
 *  Constructors / helpers immutables
 * ------------------------------------------------------------------ */

let __id = 0;
function makeId(prefix: string): string {
  __id += 1;
  return `${prefix}-${__id}`;
}

export function emptyQueryState(): QueryState {
  return {
    groups: [
      {
        id: makeId("g"),
        combinator: "and",
        conditions: [],
      },
    ],
    sort: [],
    page: 1,
    perPage: 50,
  };
}

export function emptyCondition(): FilterCondition {
  return {
    id: makeId("c"),
    field: "url",
    operator: "contains",
    value: "",
  };
}

/** Liste des opérateurs valides par champ. */
export function operatorsForField(field: FilterField): FilterOperator[] {
  switch (field) {
    case "url":
    case "template":
    case "section":
      return ["eq", "in", "contains", "regex"];
    case "bot":
      return ["eq", "in"];
    case "status":
      return ["eq", "in", "gte", "lte", "between"];
    case "depth":
    case "ttfb":
    case "hits":
      return ["eq", "gte", "lte", "between"];
    case "host":
      // Un vhost exact par requête côté backend (build_host_clause).
      return ["eq"];
    case "indexable":
      // Booléen : indexable = true / false.
      return ["eq"];
    case "metric":
      // Expression « nom op valeur » (marge>=50) validée côté backend.
      return ["eq"];
  }
}

/**
 * Garde-fou côté UI : valide la regex POSIX/JS avant envoi au backend
 * pour éviter une 422 et offrir un feedback live à l'utilisateur.
 */
export function isValidRegex(pattern: string): boolean {
  if (!pattern) return true;
  try {
    new RegExp(pattern);
    return true;
  } catch {
    return false;
  }
}

/* ------------------------------------------------------------------ *
 *  Sérialisation vers backend params
 * ------------------------------------------------------------------ */

/**
 * Params plats compris par les endpoints listing du backend Phase 2.
 *
 * Volontairement open-ended (string | number | undefined) parce que les
 * différents endpoints (top-urls / orphans / stale / sample-hits…)
 * partagent la majorité des params mais pas tous.
 */
export type BackendParams = Record<
  string,
  string | number | string[] | undefined
>;

/**
 * Convertit un `QueryState` en params backend.
 *
 * Stratégie :
 *   - filtres `url` :
 *       eq        → url_glob = value
 *       in        → url_regex = ^(v1|v2|v3)$
 *       contains  → url_glob = %v%
 *       regex     → url_regex = value
 *   - filtres `section` :
 *       eq | in   → section = "blog" | "blog,produit"
 *   - filtres `bot` :
 *       eq        → bot_family = value
 *       in        → bot_family = first (le backend ne supporte qu'un bot
 *                   par requête en V1 ; on prend le premier et on
 *                   laissera le filtre côté client gérer le reste)
 *   - filtres `status` :
 *       gte/eq/lte → status_min / status_max
 *       between   → status_min + status_max
 *   - sort : "field:asc,field2:desc" (premier critère uniquement en V1
 *     car backend whitelist les champs un par un)
 *
 *   Champs non reconnus / non sérialisables côté backend (depth, ttfb,
 *   hits, template, regex sur status, OR de groupes) : ignorés et laissés
 *   au filtrage côté client en post-traitement (T-F-29 panel calcule sur
 *   le set retourné).
 */
export function queryStateToParams(state: QueryState): BackendParams {
  const params: BackendParams = {};
  // V1 : on aplatit les groupes et on ne respecte que les conditions AND
  // au sein du premier groupe. Le combinator OR au niveau group->group
  // sera géré en V2 quand le backend exposera un /filter avec spec POST.
  const conditions = state.groups.flatMap((g) => g.conditions);

  for (const c of conditions) {
    serializeCondition(c, params);
  }

  if (state.sort.length > 0) {
    const first = state.sort[0];
    params.sort = `${first.field}:${first.direction}`;
  }

  if (state.page && state.page > 1) params.page = state.page;
  if (state.perPage && state.perPage !== 50) params.per_page = state.perPage;

  return params;
}

function serializeCondition(c: FilterCondition, out: BackendParams): void {
  switch (c.field) {
    case "url":
      serializeUrlCondition(c, out);
      break;
    case "section":
      if (typeof c.value === "string" && c.value) out.section = c.value;
      else if (Array.isArray(c.value)) out.section = c.value.join(",");
      break;
    case "bot":
      if (typeof c.value === "string" && c.value) out.bot_family = c.value;
      else if (Array.isArray(c.value) && c.value.length > 0)
        out.bot_family = c.value[0];
      break;
    case "template":
      serializeTemplateCondition(c, out);
      break;
    case "status":
      serializeStatusCondition(c, out);
      break;
    case "host":
      if (typeof c.value === "string" && c.value) out.host = c.value;
      break;
    case "indexable":
      // Valeur "true" / "false" (Select booléen). Toute autre valeur =
      // « indifférent » → non sérialisé (pas de filtre).
      if (c.value === "true" || c.value === "false") out.indexable = c.value;
      break;
    case "metric":
      if (typeof c.value === "string" && c.value) out.metric_filter = c.value;
      break;
    // depth / ttfb / hits : pas de support backend natif → ignoré
  }
}

function serializeUrlCondition(c: FilterCondition, out: BackendParams): void {
  if (c.operator === "eq" && typeof c.value === "string") {
    out.url_glob = c.value;
  } else if (c.operator === "contains" && typeof c.value === "string") {
    if (c.value) out.url_glob = `%${c.value}%`;
  } else if (c.operator === "regex" && typeof c.value === "string") {
    if (c.value) out.url_regex = c.value;
  } else if (c.operator === "in" && Array.isArray(c.value)) {
    const escaped = c.value
      .map((v) => String(v).replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
      .join("|");
    if (escaped) out.url_regex = `^(${escaped})$`;
  }
}

function serializeTemplateCondition(
  c: FilterCondition,
  out: BackendParams,
): void {
  if (c.operator === "eq" && typeof c.value === "string") {
    if (c.value) out.template = c.value;
  } else if (c.operator === "contains" && typeof c.value === "string") {
    if (c.value) out.template_glob = `%${c.value}%`;
  } else if (c.operator === "regex" && typeof c.value === "string") {
    if (c.value) out.template_regex = c.value;
  } else if (c.operator === "in" && Array.isArray(c.value)) {
    const escaped = c.value
      .map((v) => String(v).replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
      .join("|");
    if (escaped) out.template_regex = `^(${escaped})$`;
  }
}

function serializeStatusCondition(
  c: FilterCondition,
  out: BackendParams,
): void {
  if (c.operator === "eq" && typeof c.value === "number") {
    out.status_min = c.value;
    out.status_max = c.value;
  } else if (c.operator === "gte" && typeof c.value === "number") {
    out.status_min = c.value;
  } else if (c.operator === "lte" && typeof c.value === "number") {
    out.status_max = c.value;
  } else if (
    c.operator === "between" &&
    Array.isArray(c.value) &&
    c.value.length === 2
  ) {
    out.status_min = c.value[0];
    out.status_max = c.value[1];
  } else if (c.operator === "in" && Array.isArray(c.value)) {
    // Best effort : on prend min/max
    const nums = c.value.map((v) => Number(v)).filter((n) => !Number.isNaN(n));
    if (nums.length > 0) {
      out.status_min = Math.min(...nums);
      out.status_max = Math.max(...nums);
    }
  }
}

/* ------------------------------------------------------------------ *
 *  Désérialisation : params backend → QueryState (Data Explorer 6.1)
 * ------------------------------------------------------------------ */

/**
 * Inverse best-effort de :func:`queryStateToParams` : reconstruit un
 * `QueryState` visuel (un seul groupe AND) depuis les clés de périmètre
 * d'un segment nommé, pour l'éditer dans le builder.
 *
 * Round-trip au niveau des params : `queryStateToParams(paramsToQueryState(p))`
 * reproduit `p` pour les clés de périmètre supportées. Les heuristiques
 * d'inversion :
 *   - `url_glob = %x%`  → url contains x ; sinon url eq (glob brut) ;
 *   - `url_regex`       → url regex ;
 *   - `section` avec virgule → section in [...] ; sinon section eq ;
 *   - `status_min/max` égaux → status eq ; deux bornes → between ;
 *     une seule → gte / lte ;
 *   - `template*`, `host`, `indexable`, `metric_filter` → condition directe.
 */
export function paramsToQueryState(
  params: Record<string, string | number | undefined>,
): QueryState {
  const conditions: FilterCondition[] = [];
  const add = (
    field: FilterField,
    operator: FilterOperator,
    value: FilterValue,
  ): void => {
    conditions.push({ id: makeId("c"), field, operator, value });
  };
  const str = (v: string | number | undefined): string | undefined =>
    v === undefined || v === "" ? undefined : String(v);
  const unwrap = (glob: string): string | null =>
    glob.length >= 2 && glob.startsWith("%") && glob.endsWith("%")
      ? glob.slice(1, -1)
      : null;

  const urlGlob = str(params.url_glob);
  const urlRegex = str(params.url_regex);
  if (urlGlob !== undefined) {
    const inner = unwrap(urlGlob);
    if (inner !== null) add("url", "contains", inner);
    else add("url", "eq", urlGlob);
  } else if (urlRegex !== undefined) {
    add("url", "regex", urlRegex);
  }

  const section = str(params.section);
  if (section !== undefined) {
    if (section.includes(",")) {
      add(
        "section",
        "in",
        section
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      );
    } else {
      add("section", "eq", section);
    }
  }

  const bot = str(params.bot_family);
  if (bot !== undefined) add("bot", "eq", bot);

  const tpl = str(params.template);
  const tplGlob = str(params.template_glob);
  const tplRegex = str(params.template_regex);
  if (tpl !== undefined) {
    add("template", "eq", tpl);
  } else if (tplGlob !== undefined) {
    const inner = unwrap(tplGlob);
    if (inner !== null) add("template", "contains", inner);
    else add("template", "eq", tplGlob);
  } else if (tplRegex !== undefined) {
    add("template", "regex", tplRegex);
  }

  const nmin = toNumber(params.status_min);
  const nmax = toNumber(params.status_max);
  if (nmin !== undefined && nmax !== undefined) {
    if (nmin === nmax) add("status", "eq", nmin);
    else add("status", "between", [nmin, nmax]);
  } else if (nmin !== undefined) {
    add("status", "gte", nmin);
  } else if (nmax !== undefined) {
    add("status", "lte", nmax);
  }

  const host = str(params.host);
  if (host !== undefined) add("host", "eq", host);

  const indexable = str(params.indexable);
  if (indexable === "true" || indexable === "false") {
    add("indexable", "eq", indexable);
  }

  const metric = str(params.metric_filter);
  if (metric !== undefined) add("metric", "eq", metric);

  return {
    groups: [{ id: makeId("g"), combinator: "and", conditions }],
    sort: [],
    page: 1,
    perPage: 50,
  };
}

function toNumber(v: string | number | undefined): number | undefined {
  if (v === undefined || v === "") return undefined;
  const n = Number(v);
  return Number.isNaN(n) ? undefined : n;
}

/* ------------------------------------------------------------------ *
 *  Mutations immutables
 * ------------------------------------------------------------------ */

export function addCondition(
  state: QueryState,
  groupId: string,
): QueryState {
  return {
    ...state,
    groups: state.groups.map((g) =>
      g.id === groupId
        ? { ...g, conditions: [...g.conditions, emptyCondition()] }
        : g,
    ),
  };
}

export function removeCondition(
  state: QueryState,
  groupId: string,
  conditionId: string,
): QueryState {
  return {
    ...state,
    groups: state.groups.map((g) =>
      g.id === groupId
        ? { ...g, conditions: g.conditions.filter((c) => c.id !== conditionId) }
        : g,
    ),
  };
}

export function updateCondition(
  state: QueryState,
  groupId: string,
  conditionId: string,
  patch: Partial<FilterCondition>,
): QueryState {
  return {
    ...state,
    groups: state.groups.map((g) =>
      g.id === groupId
        ? {
            ...g,
            conditions: g.conditions.map((c) =>
              c.id === conditionId ? { ...c, ...patch } : c,
            ),
          }
        : g,
    ),
  };
}

export function addGroup(state: QueryState): QueryState {
  return {
    ...state,
    groups: [
      ...state.groups,
      { id: makeId("g"), combinator: "and", conditions: [] },
    ],
  };
}

export function removeGroup(state: QueryState, groupId: string): QueryState {
  return { ...state, groups: state.groups.filter((g) => g.id !== groupId) };
}

export function setSort(state: QueryState, sort: SortSpec[]): QueryState {
  return { ...state, sort };
}
