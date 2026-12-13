"use client";

/**
 * Phase 6.5 étape 2 — Connecteur Matomo : synchronise une métrique
 * Matomo (par URL de page) vers les métriques externes de la session.
 * Matomo étant self-hosted, l'utilisateur fournit URL, token et idSite.
 */

import { useState } from "react";

import { useMatomoMetrics, useMatomoSync } from "@/hooks/queries/useUrlMetrics";

interface Props {
  sessionId: string;
}

const DAYS_OPTIONS = [7, 28, 90, 365];

export function MatomoSyncPanel({ sessionId }: Props) {
  const { data: metrics = {} } = useMatomoMetrics();
  const sync = useMatomoSync(sessionId);
  const metricKeys = Object.keys(metrics).filter(
    (k) => typeof metrics[k] === "string",
  );

  const [baseUrl, setBaseUrl] = useState("");
  const [token, setToken] = useState("");
  const [siteId, setSiteId] = useState("");
  const [metric, setMetric] = useState("nb_visits");
  const [days, setDays] = useState(28);

  const submit = () => {
    if (!baseUrl.trim() || !token.trim() || !siteId.trim()) return;
    sync.mutate({
      base_url: baseUrl.trim(),
      token_auth: token.trim(),
      site_id: siteId.trim(),
      metric,
      days,
    });
  };

  return (
    <div className="rounded-md border border-line bg-bg px-4 py-3">
      <div className="mb-1 text-[10px] font-bold uppercase tracking-[0.14em] text-text-5">
        Connecteur Matomo
      </div>
      <p className="m-0 mb-2 text-[12px] text-text-3">
        Importe une métrique Matomo par URL. Le token part en POST et n&apos;est
        jamais journalisé ; l&apos;URL doit être publiquement joignable.
      </p>
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <label className="flex flex-col gap-1 text-[11px] text-text-4">
          <span>URL Matomo</span>
          <input
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
            placeholder="https://analytics.exemple.com"
            aria-label="URL de base Matomo"
            className="h-8 w-52 rounded-md border border-line bg-bg-2 px-2 text-[12px] text-text outline-none focus:border-cyan"
          />
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-4">
          <span>Token</span>
          <input
            type="password"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="token_auth"
            aria-label="Token Matomo"
            className="h-8 w-40 rounded-md border border-line bg-bg-2 px-2 font-mono text-[12px] text-text outline-none focus:border-cyan"
          />
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-4">
          <span>idSite</span>
          <input
            value={siteId}
            onChange={(e) => setSiteId(e.target.value)}
            placeholder="1"
            aria-label="idSite Matomo"
            className="h-8 w-16 rounded-md border border-line bg-bg-2 px-2 font-mono text-[12px] text-text outline-none focus:border-cyan"
          />
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-4">
          <span>Métrique</span>
          <select
            value={metric}
            onChange={(e) => setMetric(e.target.value)}
            aria-label="Métrique Matomo"
            className="h-8 rounded-md border border-line bg-bg-2 px-2 text-[12px] text-text outline-none focus:border-cyan"
          >
            {metricKeys.length === 0 && (
              <option value="nb_visits">nb_visits</option>
            )}
            {metricKeys.map((k) => (
              <option key={k} value={k}>
                {k} → {metrics[k]}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-4">
          <span>Fenêtre</span>
          <select
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            aria-label="Fenêtre Matomo (jours)"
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
          disabled={
            !baseUrl.trim() || !token.trim() || !siteId.trim() || sync.isPending
          }
          className="h-8 rounded-md border border-blue/50 bg-blue/10 px-3 text-[12px] font-semibold text-blue hover:bg-blue/20 disabled:opacity-50"
        >
          {sync.isPending ? "Synchronisation…" : "Synchroniser"}
        </button>
      </form>
      {sync.isError && (
        <p role="alert" className="m-0 mt-2 text-[12px] text-red">
          Échec Matomo : {sync.error.message}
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
