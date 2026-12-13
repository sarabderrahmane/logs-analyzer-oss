import { DonutScore } from "@/components/dashboard/charts";
import {
  Card,
  StatCard,
  type StatCardTone,
} from "@/components/dashboard/components";
import { getSegmentSummary, type Session } from "@/lib/api";
import { getCachedDashboardSummary } from "@/lib/server/dashboardSummary";
import { hasSegmentParams, type SegmentBackendParams } from "@/lib/segments";

interface Props {
  session: Session;
  segmentParams?: SegmentBackendParams;
}

function wasteToneFor(wastePct: number | null | undefined): StatCardTone {
  if (wastePct === null || wastePct === undefined) return "muted";
  if (wastePct > 30) return "red";
  if (wastePct > 15) return "amber";
  return "emerald";
}

export async function KpiHeroSection({ session, segmentParams = {} }: Props) {
  const segmented = hasSegmentParams(segmentParams);
  const [summary, segmentSummary] = await Promise.all([
    getCachedDashboardSummary(session.id).catch(() => null),
    segmented
      ? getSegmentSummary(session.id, segmentParams).catch(() => null)
      : Promise.resolve(null),
  ]);
  const waste = summary?.waste ?? null;

  const total = segmentSummary?.total_hits ?? session.total_hits ?? 0;
  const gbHits = segmentSummary?.googlebot_hits ?? session.googlebot_hits ?? 0;
  const aiHits = segmented ? 0 : (session.ai_bot_hits ?? 0);
  const spoofs = segmented ? 0 : (session.spoofed_hits ?? 0);
  const gbShare = total > 0 ? Math.round((gbHits / total) * 100) : 0;
  const aiShare = total > 0 ? Math.round((aiHits / total) * 100) : 0;
  const analyzedCount = segmented
    ? (segmentSummary?.top_templates.length ?? 0)
    : (summary?.top_urls.length ?? 0);

  return (
    <div className="grid grid-cols-1 gap-5 md:grid-cols-[minmax(260px,320px)_1fr]">
      <Card>
        <div className="flex flex-col items-center gap-3.5 px-0 pb-1 pt-2">
          <div className="text-[10px] font-bold uppercase tracking-[0.16em] text-text-4">
            {segmented ? "Part Googlebot segment" : "Part Googlebot"}
          </div>
          <DonutScore
            value={gbShare}
            size={200}
            color="#10B981"
            sublabel="du trafic"
            label={`${gbHits.toLocaleString("fr-FR")} hits`}
          />
          <div className="text-[11px] text-text-3">
            sur {total.toLocaleString("fr-FR")} hits totaux
          </div>
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 lg:grid-rows-2">
        <StatCard
          label="Hits totaux"
          value={total.toLocaleString("fr-FR")}
          sublabel={segmented ? "dans le segment" : "ingeres"}
          tone="blue"
        />
        <StatCard
          label="Googlebot"
          value={gbHits.toLocaleString("fr-FR")}
          sublabel={`${gbShare}% du trafic`}
          tone="emerald"
        />
        <StatCard
          label="Bots IA"
          value={aiHits.toLocaleString("fr-FR")}
          sublabel={segmented ? "hors segment" : `${aiShare}% - GPT/Claude/Perplexity`}
          tone={segmented ? "muted" : "violet"}
        />
        <StatCard
          label="Spoofs"
          value={spoofs.toLocaleString("fr-FR")}
          sublabel={
            segmented
              ? "hors segment"
              : spoofs > 0
                ? "UA usurpee, hors IP officielle"
                : "aucune usurpation detectee"
          }
          tone={!segmented && spoofs > 0 ? "red" : "muted"}
        />
        <StatCard
          label="Gaspillage"
          value={waste ? `${waste.waste_pct}%` : "-"}
          sublabel={segmented ? "session globale" : "budget crawl perdu"}
          tone={wasteToneFor(waste?.waste_pct)}
        />
        <StatCard
          label="URLs analysees"
          value={analyzedCount.toLocaleString("fr-FR")}
          sublabel={segmented ? "templates du segment" : "dans le top 25"}
          tone="cyan"
        />
      </div>
    </div>
  );
}
