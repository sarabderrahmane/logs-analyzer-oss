"use client";

/**
 * T-F-47 / Phase 3.1 — Table top IPs suspectes via DataTable virtualisée.
 *
 * Tri par score desc par défaut. Persistence localStorage via persistKey.
 * Affiche le score, les raisons (labels lisibles) et l'incertitude
 * (hits indéterminés) séparément du spoof avéré.
 */
import { type ColumnDef } from "@tanstack/react-table";
import { useMemo } from "react";

import { DataTable } from "@/components/ui/DataTable";
import type { SpoofItem } from "@/hooks/queries/useSpoofs";

interface Props {
  sessionId: string;
  items: SpoofItem[];
}

const REASON_LABELS: Record<string, string> = {
  ip_outside_official_range: "IP hors range officiel",
  polymorphic_user_agent: "User-Agent polymorphe",
  pipeline_flagged_spoofed: "Flag pipeline (IP range / FCrDNS)",
};

export function TopSpoofIps({ sessionId, items }: Props) {
  const columns = useMemo<ColumnDef<SpoofItem, unknown>[]>(
    () => [
      {
        id: "family",
        header: "Bot annoncé",
        accessorKey: "family",
        cell: ({ getValue }) => (
          <span className="font-mono text-[12px] text-text">
            {String(getValue() ?? "")}
          </span>
        ),
      },
      {
        id: "client_ip",
        header: "IP",
        accessorKey: "client_ip",
        cell: ({ getValue }) => (
          <span className="font-mono text-[12px] text-text-2">
            {String(getValue() ?? "")}
          </span>
        ),
      },
      {
        id: "hits",
        header: "Hits",
        accessorKey: "hits",
        cell: ({ getValue }) => (
          <span className="font-mono text-[12px] text-text-2">
            {Number(getValue() ?? 0).toLocaleString("fr-FR")}
          </span>
        ),
      },
      {
        id: "score",
        header: "Score",
        accessorKey: "score",
        cell: ({ getValue }) => {
          const score = Number(getValue() ?? 0);
          const cls =
            score >= 60
              ? "bg-red/20 text-red"
              : score >= 30
                ? "bg-amber/20 text-amber"
                : "bg-sky-500/20 text-sky-400";
          return (
            <span
              className={`rounded px-2 py-0.5 font-mono text-[11px] font-bold ${cls}`}
            >
              {score}
            </span>
          );
        },
      },
      {
        id: "reasons",
        header: "Raisons",
        accessorFn: (row) => row.reasons ?? [],
        enableSorting: false,
        cell: ({ getValue }) => {
          const reasons = (getValue() as string[]) ?? [];
          if (reasons.length === 0) {
            return <span className="text-[11px] text-text-4">—</span>;
          }
          return (
            <div className="flex flex-wrap gap-1">
              {reasons.map((r) => (
                <span
                  key={r}
                  className="rounded bg-bg-3 px-1.5 py-0.5 text-[10px] text-text-2"
                >
                  {REASON_LABELS[r] ?? r}
                </span>
              ))}
            </div>
          );
        },
      },
      {
        id: "inconclusive_hits",
        header: "Indéterminés",
        accessorKey: "inconclusive_hits",
        cell: ({ getValue }) => {
          const n = Number(getValue() ?? 0);
          return (
            <span
              className="font-mono text-[11px] text-sky-400"
              title="Hits dont l'authenticité n'a pas pu être tranchée (timeout DNS, IP privée, ranges non chargées)."
            >
              {n > 0 ? n.toLocaleString("fr-FR") : "—"}
            </span>
          );
        },
      },
    ],
    [],
  );

  return (
    <DataTable
      data={items}
      columns={columns}
      ariaLabel="Top IPs suspectes"
      initialSorting={[{ id: "score", desc: true }]}
      persistKey={{ scope: sessionId, tableKey: "spoof-radar-top-ips" }}
      empty={
        <p className="px-4 py-8 text-center text-[13px] text-text-3">
          Aucune IP suspecte détectée.
        </p>
      }
    />
  );
}
