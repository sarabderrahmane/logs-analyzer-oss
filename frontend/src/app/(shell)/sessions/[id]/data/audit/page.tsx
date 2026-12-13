
import { AuditLogClient } from "@/components/audit/AuditLogClient";
import { SectionCard } from "@/components/ui";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function AuditLogPage({ params }: PageProps) {
  const { id } = await params;
  return (
    <div className="content flex flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="mt-1 max-w-prose text-[12px] text-text-3">
            Historique des événements (création, mise à jour, suppression
            de session, vues sauvegardées, alertes, etc.). Filtrable par
            action, type cible et plage de dates.
          </p>
        </div>
      </header>

      <SectionCard
        eyebrow="Traçabilité"
        title="Événements horodatés — RBAC ready"
      >
        <AuditLogClient sessionId={id} />
      </SectionCard>
    </div>
  );
}
