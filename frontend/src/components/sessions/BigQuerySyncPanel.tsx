"use client";

/**
 * Phase 6.5 étape 3 — Connecteur BigQuery : exécute une requête SQL
 * renvoyant (url, valeur) et importe la métrique dans la session.
 * Auth via le Service Account Google (scope bigquery.readonly), à
 * autoriser en Data Viewer + Job User sur le projet.
 */

import { useState } from "react";

import { useBigQuerySync } from "@/hooks/queries/useUrlMetrics";

interface Props {
  sessionId: string;
}

const inputCls =
  "h-8 rounded-md border border-line bg-bg-2 px-2 text-[12px] text-text outline-none focus:border-cyan";

export function BigQuerySyncPanel({ sessionId }: Props) {
  const sync = useBigQuerySync(sessionId);

  const [projectId, setProjectId] = useState("");
  const [query, setQuery] = useState("");
  const [urlColumn, setUrlColumn] = useState("url");
  const [valueColumn, setValueColumn] = useState("");
  const [metricName, setMetricName] = useState("");

  const ready =
    projectId.trim() &&
    query.trim() &&
    urlColumn.trim() &&
    valueColumn.trim() &&
    metricName.trim();

  const submit = () => {
    if (!ready) return;
    sync.mutate({
      project_id: projectId.trim(),
      query: query.trim(),
      url_column: urlColumn.trim(),
      value_column: valueColumn.trim(),
      metric_name: metricName.trim(),
    });
  };

  return (
    <div className="rounded-md border border-line bg-bg px-4 py-3">
      <div className="mb-1 text-[10px] font-bold uppercase tracking-[0.14em] text-text-5">
        Connecteur BigQuery
      </div>
      <p className="m-0 mb-2 text-[12px] text-text-3">
        Exécute une requête BigQuery renvoyant deux colonnes (URL, valeur). Le
        Service Account Google doit être « Data Viewer » + « Job User » sur le
        projet ; la requête n&apos;est jamais journalisée.
      </p>
      <form
        className="flex flex-col gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <div className="flex flex-wrap items-end gap-2">
          <label className="flex flex-col gap-1 text-[11px] text-text-4">
            <span>Projet</span>
            <input
              value={projectId}
              onChange={(e) => setProjectId(e.target.value)}
              placeholder="mon-projet-gcp"
              aria-label="Projet BigQuery"
              className={`${inputCls} w-48 font-mono`}
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] text-text-4">
            <span>Colonne URL</span>
            <input
              value={urlColumn}
              onChange={(e) => setUrlColumn(e.target.value)}
              placeholder="url"
              aria-label="Colonne URL"
              className={`${inputCls} w-28 font-mono`}
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] text-text-4">
            <span>Colonne valeur</span>
            <input
              value={valueColumn}
              onChange={(e) => setValueColumn(e.target.value)}
              placeholder="clicks"
              aria-label="Colonne valeur"
              className={`${inputCls} w-28 font-mono`}
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] text-text-4">
            <span>Nom métrique</span>
            <input
              value={metricName}
              onChange={(e) => setMetricName(e.target.value)}
              placeholder="bq_clicks"
              aria-label="Nom de la métrique stockée"
              className={`${inputCls} w-36 font-mono`}
            />
          </label>
        </div>
        <label className="flex flex-col gap-1 text-[11px] text-text-4">
          <span>Requête (SQL standard)</span>
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="SELECT page AS url, SUM(clicks) AS clicks FROM `d.t` GROUP BY 1"
            aria-label="Requête BigQuery"
            className={`${inputCls} w-full font-mono`}
          />
        </label>
        <div className="flex justify-end">
          <button
            type="submit"
            disabled={!ready || sync.isPending}
            className="h-8 rounded-md border border-blue/50 bg-blue/10 px-3 text-[12px] font-semibold text-blue hover:bg-blue/20 disabled:opacity-50"
          >
            {sync.isPending ? "Synchronisation…" : "Synchroniser"}
          </button>
        </div>
      </form>
      {sync.isError && (
        <p role="alert" className="m-0 mt-2 text-[12px] text-red">
          Échec BigQuery : {sync.error.message}
        </p>
      )}
      {sync.isSuccess && (
        <p className="m-0 mt-2 text-[12px] text-emerald" role="status">
          ✓ {sync.data.rows_imported.toLocaleString("fr-FR")} URLs synchronisées
          ({sync.data.metrics[0]?.metric}).
        </p>
      )}
    </div>
  );
}
