import Link from "next/link";

import { AlertDetailClient } from "@/components/alerts/AlertDetailClient";
import { Button, Eyebrow, SectionCard } from "@/components/ui";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function AlertDetailPage({ params }: PageProps) {
  const { id } = await params;
  return (
    <div className="flex flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Eyebrow>Alerts · Détail</Eyebrow>
          <h1 className="m-0 text-[20px] font-bold tracking-tight text-text">
            Détail de l'alerte
          </h1>
        </div>
        <Button asChild variant="subtle" size="sm">
          <Link href="/alerts">← Retour aux alertes</Link>
        </Button>
      </header>

      <SectionCard
        eyebrow="Inspection"
        title="Configuration + historique des déclenchements"
      >
        <AlertDetailClient id={id} />
      </SectionCard>
    </div>
  );
}
