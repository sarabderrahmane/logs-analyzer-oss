/* Pur module (utilisable depuis Server + Client Components) — pas de "use client". */

import type { StatusBadgeProps } from "@/components/ui/StatusBadge";

type Tone = NonNullable<StatusBadgeProps["tone"]>;

interface StatusMeta {
  /** Couleur d'origine, conservée pour les rendus SVG (charts) qui acceptent un hex. */
  color: string;
  label: string;
  tone: Tone;
}

export const SESSION_STATUS: Record<string, StatusMeta> = {
  created: { color: "#7C8CA2", label: "Créée", tone: "neutral" },
  processing: { color: "#F59E0B", label: "En cours", tone: "warning" },
  processed: { color: "#10B981", label: "Analysée", tone: "success" },
  failed: { color: "#DC2626", label: "Échec", tone: "danger" },
};

export function sessionStatusMeta(status: string): StatusMeta {
  return (
    SESSION_STATUS[status] ?? {
      color: "#7C8CA2",
      label: status,
      tone: "neutral",
    }
  );
}
