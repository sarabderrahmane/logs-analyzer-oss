import { notFound } from "next/navigation";

import { AutoCrawlStatus } from "@/components/sessions/AutoCrawlStatus";
import { CrawlObserverImportPanel } from "@/components/sessions/CrawlObserverImportPanel";

import { getSession } from "@/lib/api";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function CrawlObserverPage({ params }: PageProps) {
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
            Crawl externe officiel de logs-analyzer. Importez l'export
            JSONL gzip de votre session CrawlObserver pour croiser les
            pages crawlées avec les hits log de la session.
          </p>
        </div>
      </header>

      <AutoCrawlStatus
        session={session}
        remoteUiBase={process.env.NEXT_PUBLIC_CRAWLOBSERVER_UI_BASE}
      />
      <CrawlObserverImportPanel sessionId={id} />
    </div>
  );
}
