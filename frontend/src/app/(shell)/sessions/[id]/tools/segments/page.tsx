import { notFound } from "next/navigation";

import { SegmentsManagerClient } from "@/components/sessions/SegmentsManagerClient";
import { SectionCard } from "@/components/ui";
import { getSession } from "@/lib/api";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function SegmentsPage({ params }: PageProps) {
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
          Un segment défini au niveau projet s&apos;applique à toutes les
          sessions du projet ; les analyses qui le référencent suivent ses
          modifications (segment « vivant », versionné).
        </p>
      </header>

      <SectionCard
        eyebrow="Phase 6.1"
        title="Gestion"
        description="Renommage, historique des révisions avec restauration (chaque restauration crée une nouvelle version), suppression."
      >
        <SegmentsManagerClient sessionId={id} />
      </SectionCard>
    </div>
  );
}
