import { notFound } from "next/navigation";

import { TtfbDistribution } from "@/components/sessions/TtfbDistribution";
import { SectionCard } from "@/components/ui";
import { getSession } from "@/lib/api";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function PerformancePage({ params }: PageProps) {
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
            Time-To-First-Byte par famille de bot. p50/p95/avg, agrégé sur
            l'ensemble de la fenêtre de logs.
          </p>
        </div>
      </header>

      <SectionCard
        eyebrow="Indicateurs"
        title="Distribution par bot"
        description="Bon < 500ms · À améliorer 500-1500ms · Lent > 1500ms (p95). Trié pire-en-premier."
      >
        <TtfbDistribution sessionId={id} />
      </SectionCard>
    </div>
  );
}
