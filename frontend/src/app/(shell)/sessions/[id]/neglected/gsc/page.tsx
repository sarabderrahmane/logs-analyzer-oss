import { notFound } from "next/navigation";

import { GscBoard } from "@/components/sessions/GscPanels";

import { getSession } from "@/lib/api";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function GscPage({ params }: PageProps) {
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
            Importez l'export CSV de Google Search Console (Pages ou
            Queries) pour croiser clics et impressions avec les hits log
            et le crawl. Mettez en lumière les pages perdues, le budget
            crawl gaspillé, et les opportunités SEO masquées.
          </p>
        </div>
      </header>

      <GscBoard sessionId={id} />
    </div>
  );
}
