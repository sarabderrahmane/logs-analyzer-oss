import { notFound } from "next/navigation";

import { UrlMetricsClient } from "@/components/sessions/UrlMetricsClient";
import { SectionCard } from "@/components/ui";
import { getSession } from "@/lib/api";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function UrlMetricsPage({ params }: PageProps) {
  const { id } = await params;
  let session;
  try {
    session = await getSession(id);
  } catch {
    notFound();
  }

  return (
    <div className="content flex flex-col gap-5">
      <header>
        <p className="mt-1 max-w-prose text-[12px] text-text-3">
          Croisez vos données métier (marge, position, conversions…) avec le
          comportement des bots : importez un CSV « url + colonnes », les
          valeurs sont rattachées aux URLs des logs.
        </p>
      </header>

      <SectionCard
        eyebrow="Phase 6.2"
        title="Import & catalogue"
        description="Colonne url obligatoire (alias : url_path, page, address). Ré-importer une métrique du même nom la remplace."
      >
        <UrlMetricsClient sessionId={id} />
      </SectionCard>
    </div>
  );
}
