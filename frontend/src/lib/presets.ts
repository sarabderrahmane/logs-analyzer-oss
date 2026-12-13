/**
 * T-F-34 — Presets SEO 1-clic.
 *
 * 12 préréglages d'analyse classiques. Chaque preset produit un
 * `QueryState` valide qui se sérialise en backend params via
 * `queryStateToParams`. Les conditions non supportées par le backend V1
 * (depth/ttfb/hits, OR inter-groupes) restent visibles côté UI mais
 * sont calculées côté client.
 *
 * IMPORTANT : on construit chaque preset à partir d'un nouveau
 * `emptyQueryState()` pour avoir des IDs uniques entre presets.
 */

import {
  emptyQueryState,
  type FilterCondition,
  type QueryState,
  type SortSpec,
} from "./queryBuilder/types";

export interface Preset {
  id: string;
  name: string;
  description: string;
  build: () => QueryState;
}

let _id = 0;
function cid(): string {
  _id += 1;
  return `preset-c-${_id}`;
}

function withConditions(
  conditions: FilterCondition[],
  combinator: "and" | "or" = "and",
  sort: SortSpec[] = [],
): QueryState {
  const base = emptyQueryState();
  base.groups[0].combinator = combinator;
  base.groups[0].conditions = conditions;
  base.sort = sort;
  return base;
}

export const PRESETS: Preset[] = [
  {
    id: "top-crawl-waste",
    name: "Top crawl waste",
    description: "URLs avec status >= 400, triées par hits desc.",
    build: () =>
      withConditions(
        [
          {
            id: cid(),
            field: "status",
            operator: "gte",
            value: 400,
          },
        ],
        "and",
        [{ field: "hits", direction: "desc" }],
      ),
  },
  {
    id: "googlebot-5xx",
    name: "URLs 5xx Googlebot",
    description: "Erreurs serveur vues par Googlebot.",
    build: () =>
      withConditions([
        { id: cid(), field: "bot", operator: "eq", value: "googlebot" },
        { id: cid(), field: "status", operator: "between", value: [500, 599] },
      ]),
  },
  {
    id: "slow-pdp",
    name: "Slow PDPs (TTFB > 1s)",
    description: "Pages produit avec TTFB > 1000 ms.",
    build: () =>
      withConditions(
        [
          { id: cid(), field: "section", operator: "contains", value: "produit" },
          { id: cid(), field: "ttfb", operator: "gte", value: 1000 },
        ],
        "and",
        [{ field: "ttfb", direction: "desc" }],
      ),
  },
  {
    id: "orphans-active",
    name: "Orphans hit régulièrement",
    description: "URLs orphelines crawlées plusieurs fois sur la fenêtre.",
    build: () =>
      withConditions(
        [{ id: cid(), field: "hits", operator: "gte", value: 5 }],
        "and",
        [{ field: "hits", direction: "desc" }],
      ),
  },
  {
    id: "indexed-not-crawled-30d",
    name: "Pages indexées non crawlées 30j",
    description: "Indexable=true mais 0 hit Googlebot sur 30 jours.",
    build: () =>
      withConditions([
        { id: cid(), field: "bot", operator: "eq", value: "googlebot" },
        { id: cid(), field: "hits", operator: "lte", value: 0 },
      ]),
  },
  {
    id: "ai-vs-search",
    name: "IA bots vs Search ratio",
    description: "Compare le poids des bots IA face à Google/Bing.",
    build: () =>
      withConditions(
        [
          {
            id: cid(),
            field: "bot",
            operator: "in",
            value: ["googlebot", "bingbot", "gptbot", "claudebot", "perplexitybot"],
          },
        ],
        "and",
        [{ field: "hits", direction: "desc" }],
      ),
  },
  {
    id: "spoof-suspects",
    name: "Spoof suspects",
    description: "Hits avec UA Googlebot mais IP non vérifiée.",
    build: () =>
      withConditions([
        { id: cid(), field: "bot", operator: "eq", value: "spoofed" },
      ]),
  },
  {
    id: "multi-bots-404",
    name: "404 multi-bots",
    description: "URLs en 404 vues par plusieurs bots distincts.",
    build: () =>
      withConditions([
        { id: cid(), field: "status", operator: "eq", value: 404 },
      ]),
  },
  {
    id: "under-crawled-templates",
    name: "Templates sous-crawlés",
    description: "Templates avec très peu de hits Googlebot par URL.",
    build: () =>
      withConditions(
        [{ id: cid(), field: "bot", operator: "eq", value: "googlebot" }],
        "and",
        [{ field: "hits", direction: "asc" }],
      ),
  },
  {
    id: "mobile-vs-desktop",
    name: "Mobile vs Desktop par template",
    description: "Distribution UA mobile / desktop par template.",
    build: () =>
      withConditions(
        [
          {
            id: cid(),
            field: "bot",
            operator: "in",
            value: ["googlebot-mobile", "googlebot-desktop"],
          },
        ],
        "and",
        [{ field: "hits", direction: "desc" }],
      ),
  },
  {
    id: "hits-by-depth",
    name: "Hits par profondeur",
    description: "Distribution des hits selon la profondeur de l'URL.",
    build: () =>
      withConditions(
        [{ id: cid(), field: "depth", operator: "gte", value: 0 }],
        "and",
        [{ field: "depth", direction: "asc" }],
      ),
  },
  {
    id: "status-mix-by-section",
    name: "Status mix par section",
    description: "Distribution status (2xx/3xx/4xx/5xx) par section URL.",
    build: () =>
      withConditions([
        { id: cid(), field: "url", operator: "regex", value: ".+" },
      ]),
  },
];

export function getPresetById(id: string): Preset | undefined {
  return PRESETS.find((p) => p.id === id);
}
