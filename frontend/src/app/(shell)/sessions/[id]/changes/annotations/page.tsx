
import { AnnotationsClient } from "@/components/sessions/AnnotationsClient";
import { SectionCard } from "@/components/ui";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function AnnotationsPage({ params }: PageProps) {
  const { id } = await params;
  return (
    <div className="content flex flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="mt-1 max-w-prose text-[12px] text-text-3">
            Marquez les releases, incidents, campagnes ou notes contextuelles
            sur la timeline. Ces annotations apparaissent ensuite dans les
            charts (TimelineChart).
          </p>
        </div>
      </header>

      <SectionCard
        eyebrow="CRUD"
        title="Gestion des annotations"
        description="Ajout / suppression depuis cette page. Les annotations sont aussi accessibles via le menu contextuel d'un point sur TimelineChart."
      >
        <AnnotationsClient sessionId={id} />
      </SectionCard>
    </div>
  );
}
