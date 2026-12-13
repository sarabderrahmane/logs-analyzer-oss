"use client";

/**
 * KPI « Pages à risque » de la vue d'ensemble — compte réel des pages en
 * zone de désindexation (>130 j sans hit Googlebot), via le hook existant.
 */

import Link from "next/link";

import { useDesindexationRisk } from "@/hooks/queries/useDesindexationRisk";

export function RiskPagesKpi({ sessionId }: { sessionId: string }) {
  const { data, isLoading } = useDesindexationRisk(sessionId);
  const total = data && !data.unavailable ? data.total : null;

  return (
    <Link
      href={`/sessions/${sessionId}/neglected/desindexation-risk`}
      className="block rounded-[10px] border border-line bg-bg-2 px-[15px] py-[13px] no-underline transition hover:border-line-2"
    >
      <div className="text-[10px] font-bold uppercase tracking-[0.09em] text-text-4">
        Pages à risque
      </div>
      <div className="mt-1.5 flex items-baseline gap-[7px] whitespace-nowrap">
        <span
          className={`ui-mono text-[20px] font-semibold ${
            total != null && total > 0 ? "text-red" : "text-text"
          }`}
        >
          {isLoading ? "…" : total != null ? total.toLocaleString("fr-FR") : "—"}
        </span>
      </div>
      <div className="mt-0.5 text-[11px] text-text-5">
        sans hit Googlebot depuis 130 j+
      </div>
    </Link>
  );
}
