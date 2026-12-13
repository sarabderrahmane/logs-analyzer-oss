import { notFound } from "next/navigation";

import { DashboardComposerLoader } from "@/components/dashboard/composer/DashboardComposerLoader";
import { getSession } from "@/lib/api";


interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function CustomDashboardPage({ params }: PageProps) {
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
            Compose ta vue : pioche des widgets dans la bibliothèque,
            réorganise par drag-and-drop. Layout sauvegardé localement par
            session.
          </p>
        </div>
      </header>

      <DashboardComposerLoader sessionId={id} />
    </div>
  );
}
