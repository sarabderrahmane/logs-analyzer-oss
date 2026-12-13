"use client";

/**
 * Phase 6.5 — Connecteur GA4 : synchronise une métrique Google Analytics
 * (par pagePath) vers les métriques externes de la session. Le Service
 * Account partagé doit être Viewer sur la propriété GA4.
 */

import { useState } from "react";

import { useGa4Metrics, useGa4Sync } from "@/hooks/queries/useUrlMetrics";

interface Props {
  sessionId: string;
}

const DAYS_OPTIONS = [7, 28, 90, 365];

export function Ga4SyncPanel({ sessionId }: Props) {
  const { data: ga4Metrics = {} } = useGa4Metrics();
  const sync = useGa4Sync(sessionId);
  // Défensif : ne garde que les entrées string → string (une réponse
  // inattendue ne doit jamais casser le rendu de la page).
  const metricKeys = Object.keys(ga4Metrics).filter(
    (k) => typeof ga4Metrics[k] === "string",
  );

  const [propertyId, setPropertyId] = useState("");
  const [metric, setMetric] = useState("sessions");
  const [days, setDays] = useState(28);

  const submit = () => {
    if (!propertyId.trim()) return;
    sync.mutate({ property_id: propertyId.trim(), metric, days });
  };

  return (
    <div className="rounded-md border border-line bg-bg px-4 py-3">
      <div className="mb-1 text-[10px] font-bold uppercase tracking-[0.14em] text-text-5">
        Connecteur Google Analytics 4
      </div>
      <p className="m-0 mb-2 text-[12px] text-text-3">
        Importe une métrique GA4 par URL (le Service Account partagé doit
        être <span className="font-mono">Viewer</span> sur la propriété).
      </p>
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <label className="flex flex-col gap-1 text-[11px] text-text-4">
          <span>ID propriété</span>
          <input
            value={propertyId}
            onChange={(e) => setPropertyId(e.target.value)}
            placeholder="123456"
            aria-label="ID de la propriété GA4"
            className="h-8 w-32 rounded-md border border-line bg-bg-2 px-2 font-mono text-[12px] text-text outline-none focus:border-cyan"
          />
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-4">
          <span>Métrique</span>
          <select
            value={metric}
            onChange={(e) => setMetric(e.target.value)}
            aria-label="Métrique GA4"
            className="h-8 rounded-md border border-line bg-bg-2 px-2 text-[12px] text-text outline-none focus:border-cyan"
          >
            {metricKeys.length === 0 && <option value="sessions">sessions</option>}
            {metricKeys.map((k) => (
              <option key={k} value={k}>
                {k} → {ga4Metrics[k]}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-4">
          <span>Fenêtre</span>
          <select
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            aria-label="Fenêtre GA4 (jours)"
            className="h-8 rounded-md border border-line bg-bg-2 px-2 text-[12px] text-text outline-none focus:border-cyan"
          >
            {DAYS_OPTIONS.map((d) => (
              <option key={d} value={d}>
                {d} j
              </option>
            ))}
          </select>
        </label>
        <button
          type="submit"
          disabled={!propertyId.trim() || sync.isPending}
          className="h-8 rounded-md border border-blue/50 bg-blue/10 px-3 text-[12px] font-semibold text-blue hover:bg-blue/20 disabled:opacity-50"
        >
          {sync.isPending ? "Synchronisation…" : "Synchroniser"}
        </button>
      </form>
      {sync.isError && (
        <p role="alert" className="m-0 mt-2 text-[12px] text-red">
          Échec GA4 : {sync.error.message}
        </p>
      )}
      {sync.isSuccess && (
        <p className="m-0 mt-2 text-[12px] text-emerald" role="status">
          ✓ {sync.data.rows_imported.toLocaleString("fr-FR")} URLs
          synchronisées ({sync.data.metrics[0]?.metric}).
        </p>
      )}
    </div>
  );
}
