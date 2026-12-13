
import { GeoScoreClient } from "@/components/sessions/GeoScoreClient";
import { SectionCard } from "@/components/ui";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function GeoScorePage({ params }: PageProps) {
  const { id } = await params;

  return (
    <div className="content flex flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="mt-1 max-w-prose text-[12px] text-text-3">
            Visibilité du site dans les LLM (Generative Engine Optimization /
            Answer Engine Optimization). Score consolidé sur les bots IA :
            chatgpt-user, oai-searchbot, claude-web, perplexity-user, etc.
          </p>
        </div>
      </header>

      <SectionCard
        eyebrow="Score"
        title="Visibilité dans les LLM"
        description="Top URLs vues par les bots IA + breakdown par moteur."
      >
        <GeoScoreClient sessionId={id} />
      </SectionCard>
    </div>
  );
}
