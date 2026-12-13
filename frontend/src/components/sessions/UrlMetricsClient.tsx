"use client";

/**
 * Phase 6.2 étape 1 — métriques externes par URL.
 *
 * Import d'un CSV « url + colonnes » (typage number/text détecté côté
 * serveur, ré-import du même nom = remplacement), catalogue des
 * métriques et suppression. Les données sont immédiatement joignables
 * à log_hits dans le SQL explorer — un snippet prêt à copier est
 * proposé. L'exploitation dans les segments est l'étape 2.
 */

import Link from "next/link";
import { useRef, useState } from "react";

import {
  useDeleteUrlMetric,
  useImportUrlMetrics,
  useUrlMetrics,
} from "@/hooks/queries/useUrlMetrics";
import { Ga4SyncPanel } from "@/components/sessions/Ga4SyncPanel";
import { MatomoSyncPanel } from "@/components/sessions/MatomoSyncPanel";
import { SplunkSyncPanel } from "@/components/sessions/SplunkSyncPanel";
import { BigQuerySyncPanel } from "@/components/sessions/BigQuerySyncPanel";

interface Props {
  sessionId: string;
}

function formatBound(value: number | null): string {
  if (value === null) return "—";
  return value.toLocaleString("fr-FR");
}

export function UrlMetricsClient({ sessionId }: Props) {
  const { data: metrics = [], isLoading } = useUrlMetrics(sessionId);
  const importMetrics = useImportUrlMetrics(sessionId);
  const deleteMetric = useDeleteUrlMetric(sessionId);
  const inputRef = useRef<HTMLInputElement>(null);
  const [confirmDelete, setConfirmDelete] = useState<string | null>(null);

  const onFile = (file: File | undefined) => {
    if (!file) return;
    importMetrics.mutate(file);
    if (inputRef.current) inputRef.current.value = "";
  };

  const sqlSnippet = `SELECT m.metric, m.value_num, COUNT(h.ts) AS hits
FROM url_metrics m
LEFT JOIN log_hits h USING (url_full_hash)
GROUP BY 1, 2 ORDER BY hits DESC LIMIT 50`;

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center gap-3">
        <input
          ref={inputRef}
          type="file"
          accept=".csv,text/csv"
          aria-label="Fichier CSV de métriques"
          onChange={(e) => onFile(e.target.files?.[0])}
          className="text-[12px] text-text-3 file:mr-3 file:rounded-md file:border file:border-line file:bg-bg-2 file:px-3 file:py-1.5 file:text-[12px] file:font-semibold file:text-text-2"
        />
        {importMetrics.isPending && (
          <span className="text-[12px] italic text-text-3">Import en cours…</span>
        )}
      </div>

      {importMetrics.isError && (
        <p role="alert" className="m-0 text-[12px] text-red">
          Échec de l&apos;import : {importMetrics.error.message}
        </p>
      )}
      {importMetrics.isSuccess && (
        <p className="m-0 text-[12px] text-emerald" role="status">
          ✓ {importMetrics.data.rows_imported.toLocaleString("fr-FR")} valeurs
          importées ({importMetrics.data.metrics.length} métrique(s)
          {importMetrics.data.rows_skipped > 0
            ? `, ${importMetrics.data.rows_skipped} ligne(s) sans URL ignorée(s)`
            : ""}
          ).
        </p>
      )}

      {isLoading ? (
        <p className="m-0 text-[12px] italic text-text-3">Chargement…</p>
      ) : metrics.length === 0 ? (
        <p className="m-0 max-w-prose text-[13px] text-text-3">
          Aucune métrique externe. Importez un CSV avec une colonne{" "}
          <code>url</code> et vos colonnes métier (marge, position,
          conversions…) — le type de chaque colonne est détecté
          automatiquement.
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-[12px]">
            <thead>
              <tr className="border-b border-line text-left text-[10px] uppercase tracking-[0.12em] text-text-4">
                <th className="py-1.5 pr-4 font-semibold">Métrique</th>
                <th className="py-1.5 pr-4 font-semibold">Type</th>
                <th className="py-1.5 pr-4 font-semibold">URLs</th>
                <th className="py-1.5 pr-4 font-semibold">Min – Max</th>
                <th className="py-1.5 pr-4 font-semibold">Import</th>
                <th className="py-1.5 font-semibold" aria-label="Actions" />
              </tr>
            </thead>
            <tbody>
              {metrics.map((m) => (
                <tr key={m.metric} className="border-b border-line/50">
                  <td className="py-1.5 pr-4 font-mono text-text">{m.metric}</td>
                  <td className="py-1.5 pr-4 text-text-3">
                    {m.kind === "number" ? "numérique" : "texte"}
                  </td>
                  <td className="py-1.5 pr-4 font-mono text-text-3">
                    {m.urls.toLocaleString("fr-FR")}
                  </td>
                  <td className="py-1.5 pr-4 font-mono text-text-3">
                    {m.kind === "number"
                      ? `${formatBound(m.min_value)} – ${formatBound(m.max_value)}`
                      : "—"}
                  </td>
                  <td className="py-1.5 pr-4 font-mono text-[11px] text-text-5">
                    {m.source_file ?? "—"}
                  </td>
                  <td className="py-1.5 text-right">
                    <button
                      type="button"
                      onClick={() => {
                        if (confirmDelete !== m.metric) {
                          setConfirmDelete(m.metric);
                          return;
                        }
                        deleteMetric.mutate(m.metric, {
                          onSettled: () => setConfirmDelete(null),
                        });
                      }}
                      className="rounded border border-line px-2 py-0.5 text-[11px] font-semibold text-red hover:border-red-2"
                    >
                      {confirmDelete === m.metric ? "Confirmer ?" : "Supprimer"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Ga4SyncPanel sessionId={sessionId} />

      <MatomoSyncPanel sessionId={sessionId} />

      <SplunkSyncPanel sessionId={sessionId} />

      <BigQuerySyncPanel sessionId={sessionId} />

      <div className="rounded-md border border-line bg-bg px-4 py-3">
        <div className="mb-1 text-[10px] font-bold uppercase tracking-[0.14em] text-text-5">
          Exploiter dans le SQL explorer
        </div>
        <p className="m-0 mb-2 text-[12px] text-text-3">
          La table <code>url_metrics</code> se joint à <code>log_hits</code>{" "}
          par <code>url_full_hash</code> —{" "}
          <Link
            href={`/sessions/${sessionId}/tools/sql-explorer`}
            className="text-blue"
          >
            ouvrir le SQL explorer
          </Link>
          .
        </p>
        <pre className="m-0 overflow-x-auto rounded bg-bg-3 p-2 font-mono text-[11px] text-text-2">
          {sqlSnippet}
        </pre>
      </div>
    </div>
  );
}
