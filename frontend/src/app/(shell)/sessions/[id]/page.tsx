/**
 * Vue d'ensemble d'une session — refonte fidèle au design Claude Design.
 *
 * Structure : jauge « Santé du crawl » + 6 KPIs, puis Activité des bots +
 * Codes de réponse, puis Anomalies prioritaires + Top URLs crawlées.
 * Le chrome (header de page, filtres, sidebar) est rendu par layout.tsx.
 * Chaque rangée streame indépendamment (Suspense).
 */

import { Suspense } from "react";
import { notFound } from "next/navigation";

import { PendingShell } from "@/components/dashboard/PendingShell";
import { sessionStatusMeta } from "@/components/dashboard/status";
import { AnomaliesPriorityCard } from "@/components/sessions/detail/AnomaliesPriorityCard";
import { OverviewActivity } from "@/components/sessions/detail/OverviewActivity";
import { OverviewHero } from "@/components/sessions/detail/OverviewHero";
import { TopUrlsCard } from "@/components/sessions/detail/TopUrlsCard";
import { Skeleton } from "@/components/ui";
import { getSession } from "@/lib/api";

interface PageProps {
  params: Promise<{ id: string }>;
}

function RowSkeleton({ className }: { className: string }) {
  return <Skeleton className={`mb-3.5 w-full ${className}`} />;
}

export default async function SessionDetailPage({ params }: PageProps) {
  const { id } = await params;

  let session;
  try {
    session = await getSession(id);
  } catch {
    notFound();
  }

  const meta = sessionStatusMeta(session.status);

  if (session.status !== "processed") {
    return <PendingShell initialSession={session} statusLabel={meta.label} />;
  }

  return (
    <div className="mx-auto w-full max-w-[1240px] px-[26px] py-[22px]">
      <Suspense fallback={<RowSkeleton className="h-[220px]" />}>
        <OverviewHero session={session} />
      </Suspense>

      <Suspense fallback={<RowSkeleton className="h-[250px]" />}>
        <OverviewActivity session={session} />
      </Suspense>

      <div className="grid gap-3.5 lg:grid-cols-2">
        <AnomaliesPriorityCard sessionId={session.id} />
        <Suspense fallback={<Skeleton className="h-[220px] w-full" />}>
          <TopUrlsCard session={session} />
        </Suspense>
      </div>
    </div>
  );
}
