import { notFound } from "next/navigation";

import { OrphansTable } from "@/components/sessions/OrphansTable";
import { SectionCard } from "@/components/ui";
import { getSession } from "@/lib/api";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function OrphansPage({ params }: PageProps) {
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
            URLs crawlées par les bots mais absentes du sitemap connu /
            enrichissement CSV. Indique un waste de budget de crawl.
          </p>
        </div>
      </header>

      <SectionCard
        eyebrow="Détection"
        title="Liste complète"
        description="Triable, filtrable, exportable en CSV. Virtualisé pour rester fluide sur 50k+ lignes."
      >
        <OrphansTable sessionId={id} />
      </SectionCard>
    </div>
  );
}
