/**
 * T-F-23 — Bots détectés + Budget crawl Googlebot.
 *
 * Server component async — fetch bots + waste indépendamment.
 */

import { HBarChart, StackedBar } from "@/components/dashboard/charts";
import { Card } from "@/components/dashboard/components";
import { getBots, getWaste, type BotRow, type WasteBreakdown } from "@/lib/api";
import { hasSegmentParams, type SegmentBackendParams } from "@/lib/segments";
import { getCachedDashboardSummary } from "@/lib/server/dashboardSummary";

const BOT_FAMILY_COLORS: Record<string, string> = {
  googlebot: "#10B981",
  bingbot: "#06B6D4",
  yandexbot: "#EF4444",
  baiduspider: "#F59E0B",
  duckduckbot: "#A3A3A3",
  ahrefsbot: "#8B5CF6",
  semrushbot: "#EC4899",
  mj12bot: "#737373",
  gptbot: "#3B82F6",
  claudebot: "#F59E0B",
  perplexitybot: "#06B6D4",
  ccbot: "#A3A3A3",
  bytespider: "#EA580C",
  applebot: "#94A3B8",
  amazonbot: "#F59E0B",
  meta_externalagent: "#3B82F6",
};

function botColor(family: string): string {
  return BOT_FAMILY_COLORS[family.toLowerCase()] ?? "#94A3B8";
}

interface Props {
  sessionId: string;
  segmentParams?: SegmentBackendParams;
}

export async function BotsAndWasteSection({
  sessionId,
  segmentParams = {},
}: Props) {
  const hasSegment = hasSegmentParams(segmentParams);
  const botFamily = String(segmentParams.bot_family ?? "googlebot");
  const [bots, waste]: [BotRow[], WasteBreakdown | null] = hasSegment
    ? await Promise.all([
        getBots(sessionId, segmentParams).catch(() => []),
        getWaste(sessionId, botFamily, segmentParams).catch(() => null),
      ])
    : await getCachedDashboardSummary(sessionId)
        .then(
          (summary): [BotRow[], WasteBreakdown | null] => [
            summary.bots,
            summary.waste,
          ],
        )
        .catch(() => [[], null]);

  const botBars = bots.slice(0, 12).map((b) => ({
    label: b.bot_family,
    sublabel:
      `${b.verified} vérifiés` +
      (b.spoofed > 0 ? ` · ${b.spoofed} spoofs` : "") +
      ((b.inconclusive ?? 0) > 0 ? ` · ${b.inconclusive} indéterminés` : ""),
    value: b.hits,
    color: botColor(b.bot_family),
  }));

  const wasteSegments = waste
    ? [
        { label: "5xx", value: waste.hits_5xx, color: "#DC2626" },
        { label: "4xx", value: waste.hits_4xx, color: "#EA580C" },
        { label: "3xx", value: waste.hits_3xx, color: "#CA8A04" },
        { label: "noindex", value: waste.hits_noindex, color: "#737373" },
        { label: "params", value: waste.hits_with_params, color: "#06B6D4" },
        { label: "static", value: waste.hits_static, color: "#3B82F6" },
      ].filter((s) => s.value > 0)
    : [];

  return (
    <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
      <Card
        title="Bots détectés"
        sub={`${bots.length} familles · IP officielle vs FCrDNS`}
        accent="blue"
      >
        {botBars.length > 0 ? (
          <HBarChart bars={botBars} />
        ) : (
          <p className="text-[13px] text-text-3">Aucun bot détecté.</p>
        )}
      </Card>

      <Card
        title={`Budget crawl ${botFamily}`}
        sub={
          waste
            ? `${waste.total.toLocaleString("fr-FR")} hits · gaspillage ${waste.waste_pct}%`
            : "Pas de données waste"
        }
        accent="red"
      >
        {wasteSegments.length > 0 && waste ? (
          <>
            <StackedBar segments={wasteSegments} />
            <div className="mt-4.5 rounded-md border-l-2 border-red bg-bg px-3.5 py-3">
              <div className="mb-1 text-[11px] text-text-3">Lecture rapide</div>
              <div className="text-[12.5px] leading-relaxed text-text">
                <b className="text-red">{waste.waste_pct}%</b> du budget crawl
                est gaspillé sur 5xx, 4xx, redirections, noindex et URLs
                paramétrées.
              </div>
            </div>
          </>
        ) : (
          <p className="text-[13px] text-text-3">
            Pas de gaspillage détecté ou pas de hits Googlebot.
          </p>
        )}
      </Card>
    </div>
  );
}
