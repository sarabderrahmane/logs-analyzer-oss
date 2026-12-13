
import { ActionPlanClient } from "@/components/sessions/ActionPlanClient";
import { SessionSegmentPicker } from "@/components/sessions/SessionSegmentPicker";
import { SectionCard } from "@/components/ui";
import { segmentParamsFromSearch } from "@/lib/segments";

interface PageProps {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

export default async function ActionPlanPage({ params, searchParams }: PageProps) {
  const { id } = await params;
  const segmentParams = segmentParamsFromSearch(await searchParams);

  return (
    <div className="content flex flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="mt-1 max-w-prose text-[12px] text-text-3">
            Actions issues des insights Logs, GSC et CrawlObserver, triees par
            severite, impact et effort.
          </p>
        </div>
      </header>

      <SessionSegmentPicker sessionId={id} />

      <SectionCard
        eyebrow="Workflow"
        title="Plan"
        description="Suivi des actions a faire, resolues ou ignorees."
      >
        <ActionPlanClient sessionId={id} segmentParams={segmentParams} />
      </SectionCard>
    </div>
  );
}
