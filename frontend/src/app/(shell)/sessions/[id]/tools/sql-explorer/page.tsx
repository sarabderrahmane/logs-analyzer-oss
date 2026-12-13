
import { SqlExplorerClient } from "@/components/sql/SqlExplorerClient";
import { SectionCard } from "@/components/ui";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function SqlExplorerPage({ params }: PageProps) {
  const { id } = await params;
  return (
    <div className="content flex flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="mt-1 max-w-prose text-[12px] text-text-3">
            Exécute des requêtes DuckDB read-only contre la session. 12
            snippets SEO prêts à l'emploi. Historique local des 20 dernières
            requêtes.
          </p>
        </div>
      </header>

      <SectionCard
        eyebrow="Avancé"
        title="DuckDB sandbox — read-only, exécution synchrone"
      >
        <SqlExplorerClient sessionId={id} />
      </SectionCard>
    </div>
  );
}
