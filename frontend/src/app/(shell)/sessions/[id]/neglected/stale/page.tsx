import { notFound } from "next/navigation";

import { StaleTable } from "@/components/sessions/StaleTable";
import { SectionCard } from "@/components/ui";
import { getSession } from "@/lib/api";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function StalePage({ params }: PageProps) {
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
            Pages référencées (sitemap, enrichissement CSV) non crawlées par
            Googlebot depuis ≥ N jours. Indique un problème d'indexation.
          </p>
        </div>
      </header>

      <SectionCard
        eyebrow="Détection"
        title="URLs ignorées par Googlebot"
        description="Filtre par durée (7/14/30/60/90j). Triable, exportable, virtualisé pour rester fluide."
      >
        <StaleTable sessionId={id} />
      </SectionCard>
    </div>
  );
}
