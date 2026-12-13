import { notFound } from "next/navigation";

import { CoverageClient } from "@/components/sessions/CoverageClient";
import { SectionCard } from "@/components/ui";
import { getSession } from "@/lib/api";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function CoveragePage({ params }: PageProps) {
  const { id } = await params;
  let session;
  try {
    session = await getSession(id);
  } catch {
    notFound();
  }

  return (
    <div className="content flex flex-col gap-5">
      <header>
        <p className="mt-1 max-w-prose text-[12px] text-text-3">
          Jours manquants ou incomplets entre le premier et le dernier hit.
          Un trou de collecte fausse silencieusement timelines, KPI et
          comparaisons.
        </p>
      </header>

      <SectionCard
        eyebrow="Phase 6.3"
        title="Couverture temporelle"
        description="Calendrier continu reconstruit côté DuckDB ; les bords de fenêtre, partiels par construction, sont exclus des jours partiels."
      >
        <CoverageClient sessionId={id} />
      </SectionCard>
    </div>
  );
}
