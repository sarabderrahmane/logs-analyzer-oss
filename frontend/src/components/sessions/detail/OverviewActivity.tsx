/**
 * Vue d'ensemble — rangée « Activité des bots » + « Codes de réponse ».
 * Serveur : fetch du résumé réel puis délégation au client interactif
 * (crosshair + tooltips au survol, standard marché).
 */

import { getCachedDashboardSummary } from "@/lib/server/dashboardSummary";
import { type Session } from "@/lib/api";

import {
  OverviewActivityClient,
  type StatusSlice,
} from "./OverviewActivityClient";

export async function OverviewActivity({ session }: { session: Session }) {
  const summary = await getCachedDashboardSummary(session.id).catch(() => null);
  if (!summary) return null;

  const waste = summary.waste;
  const total = waste.total || 0;
  const hits2xx = Math.max(
    0,
    total - waste.hits_3xx - waste.hits_4xx - waste.hits_5xx,
  );
  const slices: StatusSlice[] = [
    {
      key: "2xx",
      label: "200 OK",
      color: "#12B76A",
      pct: Math.max(0, 100 - waste.pct_3xx - waste.pct_4xx - waste.pct_5xx),
      hits: hits2xx,
    },
    { key: "3xx", label: "301 / 302", color: "#F79009", pct: waste.pct_3xx, hits: waste.hits_3xx },
    { key: "4xx", label: "404 / 4xx", color: "#F04438", pct: waste.pct_4xx, hits: waste.hits_4xx },
    { key: "5xx", label: "5xx", color: "#B42318", pct: waste.pct_5xx, hits: waste.hits_5xx },
  ];

  return (
    <OverviewActivityClient
      timeline={summary.timeline}
      slices={slices}
      sessionId={session.id}
    />
  );
}
