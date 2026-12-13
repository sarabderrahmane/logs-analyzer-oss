import { notFound } from "next/navigation";

import { LogManagerPanel } from "@/components/sessions/LogManagerPanel";

import { getSession } from "@/lib/api";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function LogManagerPage({ params }: PageProps) {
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
            Qualité de l'ingestion : format détecté, timezone, taux d'erreur
            de parsing, échantillon de lignes rejetées et reprocess. Tout est
            stocké par session pour permettre l'audit a posteriori.
          </p>
        </div>
      </header>

      <LogManagerPanel sessionId={id} />
    </div>
  );
}
