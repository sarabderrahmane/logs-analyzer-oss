
import { DesindexationRiskClient } from "@/components/sessions/DesindexationRiskClient";
import { SectionCard } from "@/components/ui";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function DesindexationRiskPage({ params }: PageProps) {
  const { id } = await params;

  return (
    <div className="content flex flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="mt-1 max-w-prose text-[12px] text-text-3">
            URLs sans hit Googlebot depuis plus de 130 jours. À ce stade,
            Google considère souvent ces pages comme obsolètes et peut les
            sortir de l'index. Action : re-crawler (sitemap submit, lien
            interne fort) ou redirect 301 si la page n'a plus de raison
            d'exister.
          </p>
        </div>
      </header>

      <SectionCard
        eyebrow="Liste"
        title="URLs à risque"
        description="Triées par jours sans crawl décroissants."
      >
        <DesindexationRiskClient sessionId={id} />
      </SectionCard>
    </div>
  );
}
