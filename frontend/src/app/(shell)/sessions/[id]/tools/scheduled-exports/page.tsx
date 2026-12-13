
import { ExportJobsPanel } from "@/components/sessions/ExportJobsPanel";
import { ScheduledExportsClient } from "@/components/sessions/scheduled-exports/ScheduledExportsClient";
import { SectionCard } from "@/components/ui";

interface PageProps {
  params: Promise<{ id: string }>;
}

export const dynamic = "force-dynamic";

export default async function ScheduledExportsPage({ params }: PageProps) {
  const { id } = await params;
  return (
    <div className="content flex flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="mt-1 max-w-prose text-[12px] text-text-3">
            Planifiez des exports analytics (top-urls, by-template, orphans,
            stale, sample-hits) à intervalles cron. Le scheduler tick toutes
            les 5 min et crée un job d'export à chaque échéance. Les jobs
            apparaissent dans l'onglet jobs habituel et sont téléchargeables
            une fois terminés.
          </p>
        </div>
      </header>

      <SectionCard
        eyebrow="CRUD"
        title="Schedules"
        description="Création / activation / édition / suppression. Les paramètres sont validés strictement côté serveur (whitelist + bornes alignées sur l'endpoint d'export manuel)."
      >
        <ScheduledExportsClient sessionId={id} />
      </SectionCard>

      {/* Remonté ici après la refonte (il n'était plus affiché nulle part) :
          historique des exports async + relance d'un job échoué. */}
      <SectionCard
        eyebrow="Exports"
        title="Exports longs"
        description="Historique des exports async créés depuis cette session, avec reprise du téléchargement quand le fichier est prêt."
      >
        <ExportJobsPanel sessionId={id} />
      </SectionCard>
    </div>
  );
}
