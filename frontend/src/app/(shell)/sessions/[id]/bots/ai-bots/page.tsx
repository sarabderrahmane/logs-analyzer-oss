
import {
  AiBotsTabsLoader,
  BotByTemplateHeatmapLoader,
} from "@/components/sessions/AiBotsPagePanels";
import { SectionCard } from "@/components/ui";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function AiBotsPage({ params }: PageProps) {
  const { id } = await params;
  return (
    <div className="content flex flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="mt-1 max-w-prose text-[12px] text-text-3">
            GPTBot, ClaudeBot, PerplexityBot, CCBot, Google-Extended,
            Bytespider, Amazonbot, OAI-SearchBot : couverture, conformite
            robots.txt, timeline et radar spoof.
          </p>
        </div>
      </header>

      <SectionCard
        eyebrow="Analyses"
        title="4 vues - Coverage, Compliance, Timeline, Spoof Radar"
      >
        <AiBotsTabsLoader sessionId={id} />
      </SectionCard>

      <SectionCard
        eyebrow="Cross-tab"
        title="Bot x Template heatmap"
        description="Quels templates interessent quels bots IA ? Click cellule = drill explore filtre."
      >
        <BotByTemplateHeatmapLoader sessionId={id} />
      </SectionCard>
    </div>
  );
}
