"use client";

import type { IntegrationStatus } from "@/hooks/queries/useIntegrations";

const MAP: Record<IntegrationStatus, { cls: string; label: string }> = {
  connected: {
    cls: "bg-emerald/20 text-emerald",
    label: "Connecté",
  },
  error: { cls: "bg-red/20 text-red", label: "Erreur" },
  pending: { cls: "bg-amber/20 text-amber", label: "En attente" },
};

export function IntegrationStatusBadge({
  status,
}: {
  status: IntegrationStatus;
}) {
  const { cls, label } = MAP[status];
  return (
    <span
      className={`rounded px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider ${cls}`}
    >
      {label}
    </span>
  );
}
