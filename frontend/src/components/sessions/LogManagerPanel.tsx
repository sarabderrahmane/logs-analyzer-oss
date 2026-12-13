"use client";

/**
 * Phase D — Panel Log Manager (qualité ingestion).
 *
 * Affiche les fichiers ingérés avec format détecté, timezone, taux d'erreur,
 * échantillon de lignes rejetées et bouton "reprocess".
 */

import { useState } from "react";

import { ChartEmptyHint } from "@/components/charts/ChartEmptyHint";
import {
  Button,
  ErrorState,
  KpiCard,
  SectionCard,
  Skeleton,
  StatusBadge,
} from "@/components/ui";
import {
  useLogManager,
  useParseErrors,
  useReprocess,
  type IngestFileRow,
} from "@/hooks/queries/useLogManager";
import { cn } from "@/lib/cn";

export interface LogManagerPanelProps {
  sessionId: string;
}

function formatBytes(n: number | null): string {
  if (n == null) return "—";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 * 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`;
  return `${(n / 1024 / 1024 / 1024).toFixed(2)} GB`;
}

function formatDate(iso: string | null): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("fr-FR", {
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

function statusTone(status: string): "info" | "success" | "warning" | "danger" {
  if (status === "processed") return "success";
  if (status === "failed") return "danger";
  if (status === "processing") return "info";
  return "warning";
}

export function LogManagerPanel({ sessionId }: LogManagerPanelProps) {
  const { data, isLoading, error } = useLogManager(sessionId);
  const [selectedFileId, setSelectedFileId] = useState<string | null>(null);
  const errors = useParseErrors(sessionId, selectedFileId, {
    enabled: Boolean(selectedFileId),
    limit: 50,
  });
  const reprocess = useReprocess(sessionId);

  if (isLoading) return <Skeleton className="h-[200px] rounded-md" />;
  if (error) {
    return <ErrorState title="Log Manager indisponible" details={String(error)} />;
  }
  if (!data || data.total === 0) {
    return (
      <ChartEmptyHint subject="Le détail des fichiers ingérés" />
    );
  }

  const aggRate = data.aggregate_error_rate * 100;
  const aggTone =
    aggRate >= 5 ? "danger" : aggRate >= 1 ? "warning" : "success";

  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label="Fichiers"
          value={data.total.toLocaleString("fr-FR")}
          tone="info"
        />
        <KpiCard
          label="Lignes lues"
          value={data.aggregate_total_lines.toLocaleString("fr-FR")}
          tone="info"
        />
        <KpiCard
          label="Hits parsés"
          value={data.aggregate_parsed_hits.toLocaleString("fr-FR")}
          tone="success"
          sublabel={`${data.aggregate_rejected_lines.toLocaleString("fr-FR")} rejetées`}
        />
        <KpiCard
          label="Taux d'erreur"
          value={`${aggRate.toFixed(2)} %`}
          tone={aggTone}
        />
      </div>

      <SectionCard
        eyebrow="Fichiers"
        title="Historique d'ingestion"
        description="Cliquez sur une ligne pour voir un échantillon des lignes rejetées."
      >
        <FilesTable
          rows={data.items}
          selectedId={selectedFileId}
          onSelect={setSelectedFileId}
          onReprocess={(id) =>
            reprocess.mutate(
              { ingestFileId: id, mode: "replace" },
              {
                onError: (e) => alert(`Reprocess échoué : ${e.message}`),
              },
            )
          }
          reprocessing={reprocess.isPending ? reprocess.variables?.ingestFileId ?? null : null}
        />
      </SectionCard>

      {selectedFileId && (
        <SectionCard
          eyebrow="Drill-down"
          title="Lignes rejetées (échantillon)"
          description="Cap 200 lignes. Pour voir la trace complète, consultez les logs backend."
        >
          {errors.isLoading ? (
            <Skeleton className="h-[200px] rounded-md" />
          ) : !errors.data || errors.data.length === 0 ? (
            <p className="rounded-md border border-line bg-bg/40 p-4 text-[12px] text-text-3">
              Aucune erreur de parsing pour ce fichier.
            </p>
          ) : (
            <table className="w-full border-collapse text-left">
              <thead>
                <tr className="border-b border-line text-text-5">
                  <th className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]">
                    #
                  </th>
                  <th className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]">
                    Raison
                  </th>
                  <th className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]">
                    Ligne brute
                  </th>
                </tr>
              </thead>
              <tbody>
                {errors.data.map((e, i) => (
                  <tr key={`${e.line_number}-${i}`} className="border-b border-line">
                    <td className="py-2 font-mono text-[11px] text-text-4">
                      {e.line_number}
                    </td>
                    <td className="py-2 font-mono text-[11px] text-text-3">
                      {e.reason ?? "—"}
                    </td>
                    <td className="ui-mono max-w-0 overflow-hidden text-ellipsis whitespace-nowrap pr-3 text-[11px] text-text-2">
                      <span title={e.raw_line ?? ""}>{e.raw_line ?? "—"}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </SectionCard>
      )}
    </div>
  );
}

interface FilesTableProps {
  rows: IngestFileRow[];
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onReprocess: (id: string) => void;
  reprocessing: string | null;
}

function FilesTable({
  rows,
  selectedId,
  onSelect,
  onReprocess,
  reprocessing,
}: FilesTableProps) {
  return (
    <table className="w-full border-collapse text-left">
      <thead>
        <tr className="border-b border-line text-text-5">
          <th className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]">
            Fichier
          </th>
          <th className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]">
            Format
          </th>
          <th className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]">
            TZ
          </th>
          <th className="py-2 text-right text-[10px] font-bold uppercase tracking-[0.14em]">
            Taille
          </th>
          <th className="py-2 text-right text-[10px] font-bold uppercase tracking-[0.14em]">
            Lignes
          </th>
          <th className="py-2 text-right text-[10px] font-bold uppercase tracking-[0.14em]">
            Rejet
          </th>
          <th className="py-2 text-right text-[10px] font-bold uppercase tracking-[0.14em]">
            Hits bot
          </th>
          <th className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]">
            Statut
          </th>
          <th className="py-2 text-right text-[10px] font-bold uppercase tracking-[0.14em]">
            Action
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => {
          const active = r.id === selectedId;
          const errorRatePct = r.error_rate * 100;
          const rateTone =
            errorRatePct >= 5
              ? "text-red"
              : errorRatePct >= 1
                ? "text-amber-3"
                : "text-emerald";
          return (
            <tr
              key={r.id}
              className={cn(
                "border-b border-line cursor-pointer hover:bg-bg-2/50",
                active && "bg-bg-2/70",
              )}
              onClick={() => onSelect(active ? null : r.id)}
            >
              <td className="py-2 pr-3 text-[12px] text-text-2">
                <div className="font-semibold">{r.file_name}</div>
                <div className="font-mono text-[10px] text-text-4">
                  {formatDate(r.ingested_at)}
                </div>
              </td>
              <td className="py-2 font-mono text-[11px] text-text-3">
                {r.detected_format ?? "—"}
              </td>
              <td className="py-2 font-mono text-[11px] text-text-3">
                {r.timezone_assumed ?? "—"}
              </td>
              <td className="py-2 text-right font-mono text-[11px] text-text-3">
                {formatBytes(r.size_bytes)}
              </td>
              <td className="py-2 text-right font-mono text-[12px] text-text-2">
                {r.parsed_hits.toLocaleString("fr-FR")}
                <span className="ml-1 text-[10px] text-text-4">
                  / {r.total_lines.toLocaleString("fr-FR")}
                </span>
              </td>
              <td className={cn("py-2 text-right font-mono text-[11px]", rateTone)}>
                {r.rejected_lines.toLocaleString("fr-FR")}
                <span className="ml-1 text-[10px]">
                  ({errorRatePct.toFixed(2)}%)
                </span>
              </td>
              <td className="py-2 text-right font-mono text-[11px] text-text-3">
                {r.bot_hits.toLocaleString("fr-FR")}
              </td>
              <td className="py-2">
                <StatusBadge tone={statusTone(r.status)}>{r.status}</StatusBadge>
              </td>
              <td
                className="py-2 text-right"
                onClick={(e) => e.stopPropagation()}
              >
                <Button
                  variant="subtle"
                  size="sm"
                  disabled={
                    !r.file_path ||
                    r.status === "processing" ||
                    reprocessing === r.id
                  }
                  onClick={() => onReprocess(r.id)}
                >
                  {reprocessing === r.id ? "…" : "Reprocess"}
                </Button>
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
