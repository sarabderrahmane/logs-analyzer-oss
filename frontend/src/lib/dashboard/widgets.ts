/**
 * F5-10 — Registre des widgets disponibles dans DashboardComposer.
 *
 * Chaque widget est un wrapper React Client autour d'un panel existant
 * (BotCrawlTimelinePanel, StatusCodeMatrixPanel, etc.) ou d'un composant
 * KPI. Le composer instancie ces widgets via `instanceId`.
 */

import type { ComponentType } from "react";

export type WidgetCategory = "kpi" | "chart" | "table";

export type WidgetSize = "sm" | "md" | "lg" | "xl";

export interface WidgetDefinition {
  /** Identifiant stable du widget (utilisé dans le layout sérialisé). */
  id: string;
  title: string;
  description: string;
  category: WidgetCategory;
  /** Taille suggérée — pilote le span colonne dans la grille. */
  defaultSize: WidgetSize;
  /** Composant client qui reçoit `sessionId`. */
  Component: ComponentType<{ sessionId: string }>;
}

import dynamic from "next/dynamic";

import {
  ActiveSeoRatioKpiWidget,
  AiBotsShareKpiWidget,
  GooglebotShareKpiWidget,
  TotalHitsKpiWidget,
} from "@/components/dashboard/composer/KpiWidgets";

// Les panels chart sont lazy-importés pour rester sous le budget bundle de
// la route /sessions/[id]/dashboard (600 KB). Chaque panel embarque sa viz
// (visx, brush…) qui est code-splittée à la demande.
const BotCrawlTimelinePanel = dynamic(
  () =>
    import("@/components/sessions/BotCrawlTimelinePanel").then(
      (m) => m.BotCrawlTimelinePanel,
    ),
  { ssr: false },
);
const DaysSinceCrawlPanel = dynamic(
  () =>
    import("@/components/sessions/DaysSinceCrawlPanel").then(
      (m) => m.DaysSinceCrawlPanel,
    ),
  { ssr: false },
);
const StatusCodeMatrixPanel = dynamic(
  () =>
    import("@/components/sessions/StatusCodeMatrixPanel").then(
      (m) => m.StatusCodeMatrixPanel,
    ),
  { ssr: false },
);
const CrawlRatioByTemplatePanel = dynamic(
  () =>
    import("@/components/sessions/CrawlRatioByTemplatePanel").then(
      (m) => m.CrawlRatioByTemplatePanel,
    ),
  { ssr: false },
);
const DiscoveryFunnelPanel = dynamic(
  () =>
    import("@/components/sessions/DiscoveryFunnelPanel").then(
      (m) => m.DiscoveryFunnelPanel,
    ),
  { ssr: false },
);
const MobileDesktopByTemplatePanel = dynamic(
  () =>
    import("@/components/sessions/MobileDesktopByTemplatePanel").then(
      (m) => m.MobileDesktopByTemplatePanel,
    ),
  { ssr: false },
);
const BotByTemplateHeatmapPanel = dynamic(
  () =>
    import("@/components/sessions/BotByTemplateHeatmapPanel").then(
      (m) => m.BotByTemplateHeatmapPanel,
    ),
  { ssr: false },
);

export const WIDGETS: WidgetDefinition[] = [
  {
    id: "kpi-total-hits",
    title: "Hits totaux",
    description: "Nombre total de hits ingérés sur la période.",
    category: "kpi",
    defaultSize: "sm",
    Component: TotalHitsKpiWidget,
  },
  {
    id: "kpi-googlebot-share",
    title: "Part Googlebot",
    description: "Volume + part du trafic Googlebot vérifié.",
    category: "kpi",
    defaultSize: "sm",
    Component: GooglebotShareKpiWidget,
  },
  {
    id: "kpi-ai-bots-share",
    title: "Part bots IA",
    description: "GPTBot, ClaudeBot, Perplexity, CCBot…",
    category: "kpi",
    defaultSize: "sm",
    Component: AiBotsShareKpiWidget,
  },
  {
    id: "kpi-active-seo-ratio",
    title: "Part SEO active",
    description: "Ratio Googlebot / total — health signal.",
    category: "kpi",
    defaultSize: "sm",
    Component: ActiveSeoRatioKpiWidget,
  },
  {
    id: "chart-bot-crawl-timeline",
    title: "Timeline crawl par bot",
    description:
      "Multi-séries timeline (Googlebot, Bingbot, GPTBot…) avec toggle légende.",
    category: "chart",
    defaultSize: "xl",
    Component: BotCrawlTimelinePanel,
  },
  {
    id: "chart-days-since-crawl",
    title: "Histogramme âge dernier crawl",
    description: "Distribution 0/1-7/8-30/31-60/61-130/>130j (règle 130 jours).",
    category: "chart",
    defaultSize: "lg",
    Component: DaysSinceCrawlPanel,
  },
  {
    id: "chart-status-code-matrix",
    title: "Matrice status codes",
    description: "Heatmap jour × code HTTP — pics 5xx visibles d'un coup d'œil.",
    category: "chart",
    defaultSize: "lg",
    Component: StatusCodeMatrixPanel,
  },
  {
    id: "chart-crawl-ratio-by-template",
    title: "Templates abandonnés",
    description: "Ratio URLs crawlées vs non crawlées par template.",
    category: "chart",
    defaultSize: "lg",
    Component: CrawlRatioByTemplatePanel,
  },
  {
    id: "chart-discovery-funnel",
    title: "Discovery Funnel",
    description: "Sitemap → Crawled → Indexable → Active.",
    category: "chart",
    defaultSize: "md",
    Component: DiscoveryFunnelPanel,
  },
  {
    id: "chart-mobile-desktop-by-template",
    title: "Mobile vs Desktop",
    description: "Split par template + alerte desktop-heavy.",
    category: "chart",
    defaultSize: "lg",
    Component: MobileDesktopByTemplatePanel,
  },
  {
    id: "chart-bot-by-template-heatmap",
    title: "Bot × Template heatmap",
    description: "Quels templates intéressent quels bots.",
    category: "chart",
    defaultSize: "xl",
    Component: BotByTemplateHeatmapPanel,
  },
];

export function getWidget(id: string): WidgetDefinition | undefined {
  return WIDGETS.find((w) => w.id === id);
}

export function defaultLayout(): string[] {
  return [
    "kpi-total-hits",
    "kpi-googlebot-share",
    "kpi-ai-bots-share",
    "kpi-active-seo-ratio",
    "chart-bot-crawl-timeline",
    "chart-days-since-crawl",
    "chart-status-code-matrix",
    "chart-crawl-ratio-by-template",
  ];
}

export const SIZE_TO_COL_SPAN: Record<WidgetSize, string> = {
  sm: "col-span-12 sm:col-span-6 lg:col-span-3",
  md: "col-span-12 lg:col-span-6",
  lg: "col-span-12 xl:col-span-8",
  xl: "col-span-12",
};
