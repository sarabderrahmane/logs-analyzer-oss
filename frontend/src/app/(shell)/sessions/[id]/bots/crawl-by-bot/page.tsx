import { notFound } from "next/navigation";

import { BotCrawlTimelinePanel } from "@/components/sessions/BotCrawlTimelinePanel";
import { SectionCard } from "@/components/ui";
import { getSession } from "@/lib/api";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function CrawlByBotPage({ params }: PageProps) {
  const { id } = await params;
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
            Une ligne par famille de bot, ajout / retrait à la volée, brush
            horizontal pour zoomer une période. Les couleurs sont stables par
            bot (Googlebot bleu, Bingbot vert, GPTBot rose, ClaudeBot orange,
            Perplexity cyan…).
          </p>
        </div>
      </header>

      <SectionCard
        eyebrow="Visualisation"
        title="Multi-séries interactives"
        description="Chaque bot a sa couleur. Cliquer sur la légende ou sur la croix d'un tag pour masquer / supprimer une série. Le brush sous le graph permet de focaliser une fenêtre temporelle."
      >
        <BotCrawlTimelinePanel sessionId={id} />
      </SectionCard>
    </div>
  );
}
