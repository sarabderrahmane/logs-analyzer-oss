import { notFound } from "next/navigation";

import { PageHealthList } from "@/components/sessions/PageHealthList";
import { SectionCard } from "@/components/ui";
import { getSession } from "@/lib/api";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function PageHealthPage({ params }: PageProps) {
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
            Score 0-100 par URL, calculé sur 5 critères : crawl récent (25 pts),
            sans erreur (20 pts), indexable (15 pts), traffic SEO actif (20 pts),
            présente dans le sitemap (20 pts). Tri par défaut score croissant —
            les pires pages remontent.
          </p>
        </div>
      </header>

      <SectionCard
        eyebrow="Diagnostic"
        title="Pages les plus à risque"
        description="Cliquer sur une URL pour drill l'audit log filtré dessus."
      >
        <PageHealthList sessionId={id} />
      </SectionCard>
    </div>
  );
}
