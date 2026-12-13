import Link from "next/link";
import { notFound } from "next/navigation";

import { CrawlVsLogsBoard } from "@/components/sessions/CrawlVsLogsPanels";

import { getSession } from "@/lib/api";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function CrawlXLogsPage({ params }: PageProps) {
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
            Croisement entre les pages crawlées par CrawlObserver et les
            hits du bot dans les logs : couverture, profondeur,
            PageRank, waste indexabilité/canonical, et orphans dans les
            deux sens. Importez d'abord un export depuis l'onglet
            <Link
              href={`/sessions/${id}/data/crawlobserver`}
              className="ml-1 text-blue underline-offset-2 hover:underline"
            >
              CrawlObserver
            </Link>
            .
          </p>
        </div>
      </header>

      <CrawlVsLogsBoard sessionId={id} />
    </div>
  );
}
