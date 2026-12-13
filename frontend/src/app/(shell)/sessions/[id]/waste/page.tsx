/**
 * Gaspillage du crawl — onglet « Synthèse » (refonte design Claude Design).
 * KPIs + répartition par cause, calculés depuis la ventilation réelle du
 * résumé de session (WasteBreakdown).
 */

import Link from "next/link";
import { notFound } from "next/navigation";

import { WasteCausesBars } from "@/components/sessions/WasteCausesBars";
import { getCachedDashboardSummary } from "@/lib/server/dashboardSummary";
import { getSession } from "@/lib/api";

interface PageProps {
  params: Promise<{ id: string }>;
}

const compact = new Intl.NumberFormat("fr-FR", {
  notation: "compact",
  maximumFractionDigits: 2,
});

function Kpi({
  label,
  value,
  valueClass = "text-text",
  sub,
}: {
  label: string;
  value: string;
  valueClass?: string;
  sub: string;
}) {
  return (
    <div className="rounded-[10px] border border-line bg-bg-2 px-[15px] py-[13px]">
      <div className="text-[10px] font-bold uppercase tracking-[0.09em] text-text-4">
        {label}
      </div>
      <div className={`ui-mono mt-1 text-[19px] font-semibold ${valueClass}`}>
        {value}
      </div>
      <div className="mt-0.5 text-[11px] text-text-5">{sub}</div>
    </div>
  );
}

export default async function WasteSynthesisPage({ params }: PageProps) {
  const { id } = await params;
  try {
    await getSession(id);
  } catch {
    notFound();
  }
  const summary = await getCachedDashboardSummary(id).catch(() => null);
  const waste = summary?.waste ?? null;

  if (!waste) {
    return (
      <div className="px-[26px] py-[18px]">
        <div className="rounded-[10px] border border-line bg-bg-2 px-6 py-10 text-center text-[13px] text-text-3">
          Résumé indisponible pour cette session — la ventilation du
          gaspillage ne peut pas être calculée.
        </div>
      </div>
    );
  }

  const causes = [
    { key: "4xx", label: "Erreurs 4xx", hits: waste.hits_4xx, pct: waste.pct_4xx, color: "#F04438" },
    { key: "5xx", label: "Erreurs 5xx", hits: waste.hits_5xx, pct: waste.pct_5xx, color: "#B42318" },
    { key: "3xx", label: "Redirections 3xx", hits: waste.hits_3xx, pct: waste.pct_3xx, color: "#F79009" },
    { key: "noindex", label: "Pages noindex", hits: waste.hits_noindex, pct: waste.pct_noindex, color: "#6941C6" },
    { key: "params", label: "URLs à paramètres", hits: waste.hits_with_params, pct: waste.pct_with_params, color: "#B45309" },
    { key: "static", label: "Ressources statiques", hits: waste.hits_static, pct: waste.pct_static, color: "#8A97A8" },
  ].sort((a, b) => b.hits - a.hits);

  return (
    <div className="px-[26px] py-[18px]">
      <div className="mb-3.5 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Kpi
          label="Budget gaspillé"
          value={`${Math.round(waste.waste_pct)} %`}
          valueClass="text-amber"
          sub="du crawl total"
        />
        <Kpi
          label="Hits sur erreurs"
          value={compact.format(waste.hits_4xx + waste.hits_5xx)}
          valueClass="text-red"
          sub="4xx + 5xx"
        />
        <Kpi
          label="URLs à paramètres"
          value={compact.format(waste.hits_with_params)}
          sub={`${Math.round(waste.pct_with_params)} % du crawl`}
        />
        <Kpi
          label="Pages noindex"
          value={compact.format(waste.hits_noindex)}
          sub={`${Math.round(waste.pct_noindex)} % du crawl`}
        />
      </div>

      <div className="rounded-[10px] border border-line bg-bg-2 p-4">
        <div className="mb-3 text-[13px] font-bold text-text">
          Où part le budget de crawl ?
        </div>
        <WasteCausesBars causes={causes} />
        <div className="mt-3 border-t border-[#EEF2F6] pt-3 text-[11.5px] text-text-3">
          Détail par cause dans les onglets{" "}
          <Link href={`/sessions/${id}/waste/orphans`}>URLs orphelines</Link>,{" "}
          <Link href={`/sessions/${id}/waste/templates`}>Par template</Link> et{" "}
          <Link href={`/sessions/${id}/waste/performance`}>TTFB serveur</Link>.
        </div>
      </div>
    </div>
  );
}
