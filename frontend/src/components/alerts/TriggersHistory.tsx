"use client";

/**
 * Phase F — Historique des déclenchements d'une alerte.
 */
import Link from "next/link";

import type { AlertTrigger } from "@/hooks/queries/useAlerts";

interface Props {
  triggers: AlertTrigger[];
}

export function TriggersHistory({ triggers }: Props) {
  if (triggers.length === 0) {
    return (
      <p className="text-[13px] text-text-3">
        Aucun déclenchement pour cette alerte.
      </p>
    );
  }
  return (
    <div className="overflow-x-auto rounded-md border border-line bg-bg-2">
      <table className="w-full text-[12px]">
        <thead>
          <tr className="border-b border-line text-left text-[10px] uppercase tracking-wider text-text-4">
            <th className="px-2 py-2">Quand</th>
            <th className="px-2 py-2">Valeur</th>
            <th className="px-2 py-2">Session</th>
            <th className="px-2 py-2">Delivery</th>
          </tr>
        </thead>
        <tbody>
          {triggers.map((t) => {
            const sessionId =
              typeof t.payload?.session_id === "string"
                ? (t.payload.session_id as string)
                : null;
            return (
              <tr key={t.id} className="border-b border-line/40">
                <td className="px-2 py-2 font-mono text-[11px] text-text-3">
                  {t.fired_at.replace("T", " ").slice(0, 19)}
                </td>
                <td className="px-2 py-2 font-mono text-[12px] text-amber">
                  {t.value !== null ? t.value : "—"}
                </td>
                <td className="px-2 py-2 font-mono text-[11px] text-text-2">
                  {sessionId ? (
                    <Link
                      href={`/sessions/${sessionId}`}
                      className="text-blue hover:underline"
                    >
                      {sessionId.slice(0, 12)}…
                    </Link>
                  ) : (
                    "—"
                  )}
                </td>
                <td className="px-2 py-2 font-mono text-[11px] text-text-3">
                  {t.delivery_status ?? "—"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
