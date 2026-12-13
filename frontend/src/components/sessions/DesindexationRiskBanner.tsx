"use client";

/**
 * EXT-A — Bandeau d'alerte URLs > 130j sans crawl Googlebot.
 *
 * Affiché en haut de la page session [id]. Lien vers la page dédiée si N >= 1.
 * Disparaît si N = 0 ou si endpoint indisponible.
 */
import Link from "next/link";

import { useDesindexationRisk } from "@/hooks/queries/useDesindexationRisk";
import { cn } from "@/lib/cn";

interface Props {
  sessionId: string;
}

export function DesindexationRiskBanner({ sessionId }: Props) {
  const { data, isLoading } = useDesindexationRisk(sessionId);
  if (isLoading) return null;
  if (!data || data.unavailable || data.total === 0) return null;

  return (
    <div
      role="alert"
      className={cn(
        "flex items-center justify-between gap-4 rounded-md border px-4 py-3",
        "border-amber/40 bg-amber/10",
      )}
    >
      <div className="flex items-center gap-3">
        <span aria-hidden className="text-xl text-amber">
          ⚠
        </span>
        <div>
          <div className="text-[13px] font-semibold text-amber">
            {data.total.toLocaleString("fr-FR")} page
            {data.total > 1 ? "s" : ""} en zone de désindexation
          </div>
          <div className="text-[11px] text-amber/80">
            Plus de 130 jours sans hit Googlebot — risque de fall-out de
            l'index Google.
          </div>
        </div>
      </div>
      <Link
        href={`/sessions/${sessionId}/neglected/desindexation-risk`}
        className={cn(
          "shrink-0 rounded-md border border-amber/50 bg-amber/20 px-3 py-1.5",
          "text-[12px] font-semibold text-amber no-underline",
          "hover:bg-amber/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-500",
        )}
      >
        Voir la liste →
      </Link>
    </div>
  );
}
