/**
 * T-F-23 — Timeline Googlebot + Distribution fréquence de crawl.
 *
 * Server component async — fetch timeline + frequency en parallèle.
 */

import { HBarChart, TimelineChart } from "@/components/dashboard/charts";
import { Card } from "@/components/dashboard/components";
import {
  getFrequency,
  getTimeline,
  type FrequencyBuckets,
  type TimelineRow,
} from "@/lib/api";
import { hasSegmentParams, type SegmentBackendParams } from "@/lib/segments";
import { getCachedDashboardSummary } from "@/lib/server/dashboardSummary";

interface Props {
  sessionId: string;
  segmentParams?: SegmentBackendParams;
}

export async function TimelineFrequencySection({
  sessionId,
  segmentParams = {},
}: Props) {
  const hasSegment = hasSegmentParams(segmentParams);
  const botFamily = String(segmentParams.bot_family ?? "googlebot");
  const [timeline, frequency]: [TimelineRow[], FrequencyBuckets | null] = hasSegment
    ? await Promise.all([
        getTimeline(sessionId, botFamily, segmentParams).catch(() => []),
        getFrequency(sessionId, {
          botFamily,
          params: segmentParams,
        }).catch(() => null),
      ])
    : await getCachedDashboardSummary(sessionId)
        .then(
          (summary): [TimelineRow[], FrequencyBuckets | null] => [
            summary.timeline,
            summary.frequency,
          ],
        )
        .catch((): [TimelineRow[], FrequencyBuckets | null] => [[], null]);

  const frequencyBars = frequency
    ? [
        {
          label: "24+ jours",
          sublabel: "très régulier",
          value: frequency.bucket_24_plus,
          color: "#10B981",
        },
        {
          label: "15–23 jours",
          sublabel: "soutenu",
          value: frequency.bucket_15_to_23,
          color: "#3B82F6",
        },
        {
          label: "8–14 jours",
          sublabel: "moyen",
          value: frequency.bucket_8_to_14,
          color: "#CA8A04",
        },
        {
          label: "1–7 jours",
          sublabel: "faible",
          value: frequency.bucket_1_to_7,
          color: "#EA580C",
        },
      ]
    : [];

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-[1.4fr_1fr]">
      <Card
        title={`Timeline ${botFamily}`}
        sub={`Hits par jour — ${timeline.length} jour${timeline.length > 1 ? "s" : ""} couverts`}
      >
        <TimelineChart points={timeline} color="#10B981" />
      </Card>

      <Card
        title="Fréquence de crawl"
        sub="Distribution des URLs sur 30 jours glissants"
      >
        {frequencyBars.length > 0 && frequencyBars.some((b) => b.value > 0) ? (
          <HBarChart bars={frequencyBars} />
        ) : (
          <p className="text-[13px] text-text-3">
            Pas assez de données pour calculer la distribution.
          </p>
        )}
      </Card>
    </div>
  );
}
