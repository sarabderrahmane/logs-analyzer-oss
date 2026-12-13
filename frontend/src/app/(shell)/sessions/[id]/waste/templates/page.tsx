import { notFound } from "next/navigation";

import { CrawlRatioByTemplatePanel } from "@/components/sessions/CrawlRatioByTemplatePanel";
import { SessionSegmentPicker } from "@/components/sessions/SessionSegmentPicker";
import { TemplatesTable } from "@/components/sessions/TemplatesTable";
import { SectionCard } from "@/components/ui";
import { getSession } from "@/lib/api";
import { segmentParamsFromSearch } from "@/lib/segments";

interface PageProps {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

export default async function TemplatesPage({ params, searchParams }: PageProps) {
  const { id } = await params;
  const segmentParams = segmentParamsFromSearch(await searchParams);
  let session;
  try {
    session = await getSession(id);
  } catch {
    notFound();
  }

  return (
    <div className="content flex flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="mt-1 max-w-prose text-[12px] text-text-3">
            Budget de crawl, performance et volumétrie agrégés par template
            (PDP, PLP, blog, etc.). Click sur un template pour drill-down.
          </p>
        </div>
      </header>

      <SessionSegmentPicker sessionId={id} />

      <SectionCard
        eyebrow="Crawl Ratio"
        title="URLs crawlées vs URLs connues"
        description="Identifie les templates 'abandonnés' par Googlebot (peu crawlés malgré beaucoup d'URLs connues). Tri ratio croissant : pires templates en haut."
      >
        <CrawlRatioByTemplatePanel
          sessionId={id}
          segmentParams={segmentParams}
        />
      </SectionCard>

      <SectionCard
        eyebrow="Agrégat"
        title="Templates détectés"
        description="Triable par hits / TTFB / volumétrie. Click sur un template pour pré-filtrer la vue d'exploration."
      >
        <TemplatesTable sessionId={id} segmentParams={segmentParams} />
      </SectionCard>
    </div>
  );
}
