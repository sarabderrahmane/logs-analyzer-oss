/**
 * Refonte (design Claude Design) — architecture d'information d'une session.
 *
 * Trois groupes (Piloter / Analyser / Atelier & confiance) de sections ;
 * chaque section analytique porte une rangée d'onglets pilules. Les slugs
 * sont mappés sur les routes réelles de l'app (app/(shell)/sessions/[id]/…).
 */

export interface SessionTab {
  /** Suffixe de route après /sessions/[id] (ex. "waste/orphans"). */
  suffix: string;
  label: string;
}

export interface SessionSection {
  /** Identifiant stable de la section (clé design). */
  key: string;
  label: string;
  /** Titre + description affichés dans le header de page (design PAGES). */
  title: string;
  description: string;
  /** Suffixe de la route par défaut de la section. */
  defaultSuffix: string;
  /** Préfixes de routes appartenant à la section (détection active). */
  match: string[];
  /** Onglets pilules (absent = pas de rangée d'onglets). */
  tabs?: SessionTab[];
  /** Badge sidebar (ex. "!" pour signaler un risque). */
  badge?: string;
}

export interface SessionNavGroup {
  label: string;
  sections: SessionSection[];
}

export const SESSION_NAV: SessionNavGroup[] = [
  {
    label: "Piloter",
    sections: [
      {
        key: "overview",
        label: "Vue d'ensemble",
        title: "Vue d'ensemble",
        description: "Santé du crawl et signaux prioritaires.",
        defaultSuffix: "",
        match: [""],
      },
      {
        key: "insights",
        label: "Anomalies",
        title: "Anomalies détectées",
        description:
          "Repérées automatiquement par le moteur d'insights, triées par sévérité.",
        defaultSuffix: "insights",
        match: ["insights"],
      },
      {
        key: "plan",
        label: "Plan d'action",
        title: "Plan d'action",
        description: "Actions triées par impact estimé et effort.",
        defaultSuffix: "action-plan",
        match: ["action-plan"],
      },
    ],
  },
  {
    label: "Analyser",
    sections: [
      {
        key: "waste",
        label: "Gaspillage du crawl",
        title: "Gaspillage du crawl",
        description: "Où part le budget de crawl, et pourquoi.",
        defaultSuffix: "waste",
        match: ["waste"],
        tabs: [
          { suffix: "waste", label: "Synthèse" },
          { suffix: "waste/orphans", label: "URLs orphelines" },
          { suffix: "waste/templates", label: "Par template" },
          { suffix: "waste/crawl-x-logs", label: "Crawl × Logs" },
          { suffix: "waste/performance", label: "TTFB serveur" },
        ],
      },
      {
        key: "neglected",
        label: "Pages délaissées",
        title: "Pages délaissées",
        description: "Pages stratégiques que les bots ignorent.",
        defaultSuffix: "neglected/stale",
        match: ["neglected"],
        badge: "!",
        tabs: [
          { suffix: "neglected/stale", label: "Pages non visitées" },
          { suffix: "neglected/desindexation-risk", label: "Risque de désindexation" },
          { suffix: "neglected/health", label: "Santé par page" },
          { suffix: "neglected/gsc", label: "GSC × Logs" },
        ],
      },
      {
        key: "bots",
        label: "Bots & IA",
        title: "Bots & IA",
        description: "Qui crawle le site, à quel rythme, selon quelles règles.",
        defaultSuffix: "bots/crawl-by-bot",
        match: ["bots"],
        tabs: [
          { suffix: "bots/crawl-by-bot", label: "Familles de bots" },
          { suffix: "bots/ai-bots", label: "Crawlers IA" },
          { suffix: "bots/ai-policy", label: "Politique IA" },
          { suffix: "bots/geo", label: "Visibilité GEO" },
          { suffix: "bots/mobile-first", label: "Mobile-first" },
          { suffix: "bots/spoof-radar", label: "Spoof radar" },
        ],
      },
      {
        key: "changes",
        label: "Quoi de neuf ?",
        title: "Quoi de neuf ?",
        description:
          "Releases et campagnes reportées sur le comportement des bots.",
        defaultSuffix: "changes/annotations",
        match: ["changes"],
      },
    ],
  },
  {
    label: "Atelier & confiance",
    sections: [
      {
        key: "tools",
        label: "Exploration & outils",
        title: "Atelier",
        description:
          "Exploration libre : filtres composables, SQL, segments, exports.",
        defaultSuffix: "tools/explore",
        match: ["tools"],
        tabs: [
          { suffix: "tools/explore", label: "Explorer" },
          { suffix: "tools/dashboard", label: "Studio graphique" },
          { suffix: "tools/sql-explorer", label: "SQL" },
          { suffix: "tools/segments", label: "Segments" },
          { suffix: "tools/scheduled-exports", label: "Exports planifiés" },
        ],
      },
      {
        key: "data",
        label: "Données & confiance",
        title: "Données & confiance",
        description:
          "Qualité d'ingestion, crawl de référence et traçabilité.",
        defaultSuffix: "data/log-manager",
        match: ["data"],
        tabs: [
          { suffix: "data/log-manager", label: "Ingestion" },
          { suffix: "data/coverage", label: "Complétude" },
          { suffix: "data/metrics", label: "Métriques externes" },
          { suffix: "data/crawlobserver", label: "CrawlObserver" },
          { suffix: "data/audit", label: "Journal d'audit" },
        ],
      },
    ],
  },
];

export function sessionHref(sessionId: string, suffix: string): string {
  return suffix ? `/sessions/${sessionId}/${suffix}` : `/sessions/${sessionId}`;
}

/** Suffixe de route courant après /sessions/[id] ("" pour la racine). */
export function currentSuffix(sessionId: string, pathname: string): string {
  const base = `/sessions/${sessionId}`;
  if (!pathname.startsWith(base)) return "";
  return pathname.slice(base.length).replace(/^\//, "");
}

/** Section active pour un pathname donné (racine -> overview). */
export function activeSection(
  sessionId: string,
  pathname: string,
): SessionSection | undefined {
  const suffix = currentSuffix(sessionId, pathname);
  const head = suffix.split("/")[0] ?? "";
  const all = SESSION_NAV.flatMap((g) => g.sections);
  // Rapport client vit sous tools/report mais sans chrome d'onglets : la
  // section tools reste active.
  return all.find((s) => s.match.includes(head));
}
