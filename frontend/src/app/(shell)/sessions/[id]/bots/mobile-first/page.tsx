import { notFound } from "next/navigation";

import { MobileFirstChart } from "@/components/sessions/MobileFirstChart";
import { MobileDesktopByTemplatePanel } from "@/components/sessions/MobileDesktopByTemplatePanel";
import { SessionSegmentPicker } from "@/components/sessions/SessionSegmentPicker";
import { SectionCard } from "@/components/ui";
import { getSession } from "@/lib/api";
import { segmentParamsFromSearch } from "@/lib/segments";

interface PageProps {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

export default async function MobileFirstPage({
  params,
  searchParams,
}: PageProps) {
  const { id } = await params;
  const segmentParams = segmentParamsFromSearch(await searchParams);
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
            Ratio entre Googlebot Smartphone et Googlebot Desktop sur les
            requêtes HTML. Indicateur santé de l'adoption Mobile-First.
          </p>
        </div>
      </header>

      <SessionSegmentPicker sessionId={id} />

      <SectionCard
        eyebrow="Indicateur"
        title="Smartphone vs Desktop"
        description="Donut global. Bandeau warning si Desktop > 20% (mauvais signe en 2026)."
      >
        <MobileFirstChart sessionId={id} />
      </SectionCard>

      <SectionCard
        eyebrow="Drill-down"
        title="Mobile vs Desktop par template"
        description="Identifie les templates encore crawlés majoritairement Desktop — les templates marqués ⚠ desktop-heavy ont moins de 50% de hits Smartphone."
      >
        <MobileDesktopByTemplatePanel
          sessionId={id}
          segmentParams={segmentParams}
        />
      </SectionCard>
    </div>
  );
}
