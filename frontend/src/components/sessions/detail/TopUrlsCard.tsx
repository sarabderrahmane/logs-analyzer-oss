/**
 * Vue d'ensemble — carte « Top URLs crawlées » (design Claude Design).
 * Top 5 réel du résumé de session ; colonnes URL / Hits / Part / Jours
 * (le code réponse n'est pas agrégé par URL dans le résumé — on affiche
 * les jours de crawl, donnée réelle disponible).
 */

import Link from "next/link";

import { getCachedDashboardSummary } from "@/lib/server/dashboardSummary";
import { type Session } from "@/lib/api";

export async function TopUrlsCard({ session }: { session: Session }) {
  const summary = await getCachedDashboardSummary(session.id).catch(() => null);
  const rows = summary?.top_urls.slice(0, 5) ?? [];
  const total = session.total_hits ?? 0;

  return (
    <div className="rounded-[10px] border border-line bg-bg-2 p-4">
      <div className="mb-2.5 flex items-center justify-between">
        <div className="text-[13px] font-bold text-text">Top URLs crawlées</div>
        <Link
          href={`/sessions/${session.id}/tools/explore`}
          className="whitespace-nowrap text-[11.5px] font-semibold"
        >
          Explorer →
        </Link>
      </div>
      <div className="grid grid-cols-[1fr_78px_56px_46px] gap-2.5 border-b border-line py-1.5 text-[10px] font-bold uppercase tracking-[0.08em] text-text-4">
        <div>URL</div>
        <div className="text-right">Hits</div>
        <div className="text-right">Part</div>
        <div className="text-right">Jours</div>
      </div>
      {rows.length === 0 && (
        <div className="py-6 text-center text-[12px] text-text-5">
          Résumé indisponible.
        </div>
      )}
      {rows.map((r, i) => (
        <div
          key={r.url_path}
          className={`grid grid-cols-[1fr_78px_56px_46px] items-center gap-2.5 py-[9px] ${
            i < rows.length - 1 ? "border-b border-[#EEF2F6]" : ""
          }`}
        >
          <div className="ui-mono truncate text-[11.5px] text-text">{r.url_path}</div>
          <div className="ui-mono text-right text-[12px] text-text">
            {r.hits.toLocaleString("fr-FR")}
          </div>
          <div className="ui-mono text-right text-[12px] text-text-3">
            {total > 0 ? `${((r.hits / total) * 100).toFixed(1).replace(".", ",")} %` : "—"}
          </div>
          <div className="ui-mono text-right text-[12px] text-text-3">
            {r.days_crawled}
          </div>
        </div>
      ))}
    </div>
  );
}
