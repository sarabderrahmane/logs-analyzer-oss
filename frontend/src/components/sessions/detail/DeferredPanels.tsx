"use client";

import dynamic from "next/dynamic";

import { LazyOnVisible, SectionCard, Skeleton } from "@/components/ui";
import type { SegmentBackendParams } from "@/lib/segments";

const ActiveInactiveCard = dynamic(
  () =>
    import("@/components/sessions/ActiveInactiveCard").then(
      (mod) => mod.ActiveInactiveCard,
    ),
  {
    ssr: false,
    loading: () => <Skeleton className="h-[170px] rounded-md" />,
  },
);

const DiscoveryFunnelPanel = dynamic(
  () =>
    import("@/components/sessions/DiscoveryFunnelPanel").then(
      (mod) => mod.DiscoveryFunnelPanel,
    ),
  {
    ssr: false,
    loading: () => <Skeleton className="h-[280px] rounded-md" />,
  },
);

const DaysSinceCrawlPanel = dynamic(
  () =>
    import("@/components/sessions/DaysSinceCrawlPanel").then(
      (mod) => mod.DaysSinceCrawlPanel,
    ),
  {
    ssr: false,
    loading: () => <Skeleton className="h-[260px] rounded-md" />,
  },
);

const StatusCodesBreakdown = dynamic(
  () =>
    import("@/components/sessions/StatusCodesBreakdown").then(
      (mod) => mod.StatusCodesBreakdown,
    ),
  {
    ssr: false,
    loading: () => <Skeleton className="h-[260px] rounded-md" />,
  },
);

const StatusCodeMatrixPanel = dynamic(
  () =>
    import("@/components/sessions/StatusCodeMatrixPanel").then(
      (mod) => mod.StatusCodeMatrixPanel,
    ),
  {
    ssr: false,
    loading: () => <Skeleton className="h-[200px] rounded-md" />,
  },
);

const ExportJobsPanel = dynamic(
  () =>
    import("@/components/sessions/ExportJobsPanel").then(
      (mod) => mod.ExportJobsPanel,
    ),
  {
    ssr: false,
    loading: () => <Skeleton className="h-[150px] rounded-md" />,
  },
);

interface DeferredPanelsProps {
  sessionId: string;
  segmentParams: SegmentBackendParams;
}

export function DeferredPanels({
  sessionId,
  segmentParams,
}: DeferredPanelsProps) {
  return (
    <>
      <LazyOnVisible
        fallback={<Skeleton className="h-[170px] rounded-md" />}
        minHeight={170}
      >
        <ActiveInactiveCard sessionId={sessionId} segmentParams={segmentParams} />
      </LazyOnVisible>

      <SectionCard
        eyebrow="SEO Funnel"
        title="Funnel de decouverte"
        description="Pour chaque URL connue : combien sont dans le sitemap, crawlees, indexables, 200 OK, puis recoivent du trafic SEO."
      >
        <LazyOnVisible
          fallback={<Skeleton className="h-[280px] rounded-md" />}
          minHeight={280}
        >
          <DiscoveryFunnelPanel
            sessionId={sessionId}
            segmentParams={segmentParams}
          />
        </LazyOnVisible>
      </SectionCard>

      <SectionCard
        eyebrow="Crawl Health"
        title="Distribution age dernier crawl Googlebot"
        description="Combien d'URLs ont ete crawlees recemment ou entrent en zone de risque de desindexation."
      >
        <LazyOnVisible
          fallback={<Skeleton className="h-[260px] rounded-md" />}
          minHeight={260}
        >
          <DaysSinceCrawlPanel
            sessionId={sessionId}
            segmentParams={segmentParams}
          />
        </LazyOnVisible>
      </SectionCard>

      <SectionCard
        eyebrow="Distribution"
        title="Status codes"
        description="Répartition des réponses HTTP retournées aux bots, groupées par classe."
      >
        <LazyOnVisible
          fallback={<Skeleton className="h-[260px] rounded-md" />}
          minHeight={260}
        >
          <StatusCodesBreakdown
            sessionId={sessionId}
            segmentParams={segmentParams}
          />
        </LazyOnVisible>
      </SectionCard>

      <SectionCard
        eyebrow="Matrice quotidienne"
        title="Status codes par jour"
        description="Heatmap quotidienne des codes HTTP retournes a Googlebot pour reperer les pics 5xx ou les vagues 404."
      >
        <LazyOnVisible
          fallback={<Skeleton className="h-[200px] rounded-md" />}
          minHeight={200}
        >
          <StatusCodeMatrixPanel
            sessionId={sessionId}
            segmentParams={segmentParams}
          />
        </LazyOnVisible>
      </SectionCard>

      <SectionCard
        eyebrow="Exports"
        title="Exports longs"
        description="Historique des exports async crees depuis cette session, avec reprise du telechargement quand le fichier est pret."
      >
        <LazyOnVisible
          fallback={<Skeleton className="h-[150px] rounded-md" />}
          minHeight={150}
        >
          <ExportJobsPanel sessionId={sessionId} />
        </LazyOnVisible>
      </SectionCard>
    </>
  );
}
