
import { InsightsClient } from "@/components/sessions/InsightsClient";
import { SectionCard } from "@/components/ui";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function InsightsPage({ params }: PageProps) {
  const { id } = await params;
  return (
    <div className="content flex flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="mt-1 max-w-prose text-[12px] text-text-3">
            Insights automatiques générés par le moteur de détection :
            crawl-waste, désindexation, mismatch robots.txt, spoof bursts,
            soft-404, regression sitemap, etc.
          </p>
        </div>
      </header>

      <SectionCard
        eyebrow="Détection"
        title="Liste"
        description="Triable par severity et pattern."
      >
        <InsightsClient sessionId={id} />
      </SectionCard>
    </div>
  );
}
