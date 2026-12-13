"use client";

/**
 * F5-10 — KPI cards client (4 widgets) consommables dans DashboardComposer.
 *
 * Récupère les agrégats via React Query (useBots) côté client pour rester
 * compatible avec l'éditeur drag-and-drop. Mêmes calculs que KpiHeroSection
 * (server) mais sans le donut, pour rester compact (1 carte = 1 widget).
 */

import { StatCard, type StatCardTone } from "@/components/dashboard/components";
import { Skeleton } from "@/components/ui";
import { useBots } from "@/hooks/queries/useBots";

interface Props {
  sessionId: string;
}

interface Aggregates {
  total: number;
  googlebot: number;
  ai: number;
  spoofs: number;
}

interface BotRow {
  bot_family: string;
  hits: number;
  spoofed?: number;
}

function aggregate(bots: BotRow[] | undefined): Aggregates {
  const list = bots ?? [];
  const total = list.reduce((sum, b) => sum + (b.hits ?? 0), 0);
  const googlebot = list
    .filter((b) => /googlebot/i.test(b.bot_family))
    .reduce((s, b) => s + (b.hits ?? 0), 0);
  const ai = list
    .filter((b) =>
      /(gptbot|claudebot|perplexity|ccbot|google-extended|bytespider|amazonbot|oai-searchbot)/i.test(
        b.bot_family,
      ),
    )
    .reduce((s, b) => s + (b.hits ?? 0), 0);
  const spoofs = list.reduce((s, b) => s + (b.spoofed ?? 0), 0);
  return { total, googlebot, ai, spoofs };
}

function pct(num: number, den: number): number {
  return den > 0 ? Math.round((num / den) * 100) : 0;
}

function KpiSkeleton() {
  return <Skeleton className="h-[88px] rounded-md" />;
}

export function TotalHitsKpiWidget({ sessionId }: Props) {
  const { data, isLoading } = useBots(sessionId);
  if (isLoading) return <KpiSkeleton />;
  const agg = aggregate(data as BotRow[] | undefined);
  return (
    <StatCard
      label="Hits totaux"
      value={agg.total.toLocaleString("fr-FR")}
      sublabel="ingérés sur la période"
      tone="blue"
    />
  );
}

export function GooglebotShareKpiWidget({ sessionId }: Props) {
  const { data, isLoading } = useBots(sessionId);
  if (isLoading) return <KpiSkeleton />;
  const agg = aggregate(data as BotRow[] | undefined);
  const share = pct(agg.googlebot, agg.total);
  return (
    <StatCard
      label="Googlebot"
      value={agg.googlebot.toLocaleString("fr-FR")}
      sublabel={`${share}% du trafic`}
      tone="emerald"
    />
  );
}

export function AiBotsShareKpiWidget({ sessionId }: Props) {
  const { data, isLoading } = useBots(sessionId);
  if (isLoading) return <KpiSkeleton />;
  const agg = aggregate(data as BotRow[] | undefined);
  const share = pct(agg.ai, agg.total);
  return (
    <StatCard
      label="Bots IA"
      value={agg.ai.toLocaleString("fr-FR")}
      sublabel={`${share}% — GPT/Claude/Perplexity…`}
      tone="violet"
    />
  );
}

function activeRatioTone(ratio: number): StatCardTone {
  if (ratio >= 70) return "emerald";
  if (ratio >= 40) return "amber";
  return "red";
}

export function ActiveSeoRatioKpiWidget({ sessionId }: Props) {
  const { data, isLoading } = useBots(sessionId);
  if (isLoading) return <KpiSkeleton />;
  const agg = aggregate(data as BotRow[] | undefined);
  const share = pct(agg.googlebot, agg.total);
  return (
    <StatCard
      label="Part SEO active"
      value={`${share}%`}
      sublabel="Googlebot / total trafic"
      tone={activeRatioTone(share)}
    />
  );
}
