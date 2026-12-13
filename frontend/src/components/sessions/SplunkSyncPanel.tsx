"use client";

/**
 * Phase 6.5 étape 3 — Connecteur Splunk : exécute une recherche SPL
 * produisant (url, valeur) et importe la métrique dans la session.
 * Splunk étant self-hosted, l'utilisateur fournit l'URL du port REST,
 * un token, la recherche SPL et les champs URL / valeur.
 */

import { useState } from "react";

import { useSplunkSync } from "@/hooks/queries/useUrlMetrics";

interface Props {
  sessionId: string;
}

const DAYS_OPTIONS = [7, 28, 90, 365];

const inputCls =
  "h-8 rounded-md border border-line bg-bg-2 px-2 text-[12px] text-text outline-none focus:border-cyan";

export function SplunkSyncPanel({ sessionId }: Props) {
  const sync = useSplunkSync(sessionId);

  const [baseUrl, setBaseUrl] = useState("");
  const [token, setToken] = useState("");
  const [search, setSearch] = useState("");
  const [urlField, setUrlField] = useState("url");
  const [valueField, setValueField] = useState("");
  const [metricName, setMetricName] = useState("");
  const [days, setDays] = useState(28);

  const ready =
    baseUrl.trim() &&
    token.trim() &&
    search.trim() &&
    urlField.trim() &&
    valueField.trim() &&
    metricName.trim();

  const submit = () => {
    if (!ready) return;
    sync.mutate({
      base_url: baseUrl.trim(),
      token: token.trim(),
      search: search.trim(),
      url_field: urlField.trim(),
      value_field: valueField.trim(),
      metric_name: metricName.trim(),
      days,
    });
  };

  return (
    <div className="rounded-md border border-line bg-bg px-4 py-3">
      <div className="mb-1 text-[10px] font-bold uppercase tracking-[0.14em] text-text-5">
        Connecteur Splunk
      </div>
      <p className="m-0 mb-2 text-[12px] text-text-3">
        Exécute une recherche SPL renvoyant une URL et une valeur par ligne. Le
        token part en en-tête et n&apos;est jamais journalisé ; l&apos;URL du
        port REST (8089) doit être joignable.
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
            <span>URL Splunk (REST)</span>
            <input
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              placeholder="https://splunk.exemple.com:8089"
              aria-label="URL de base Splunk"
              className={`${inputCls} w-56`}
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] text-text-4">
            <span>Token</span>
            <input
              type="password"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="Bearer token"
              aria-label="Token Splunk"
              className={`${inputCls} w-40 font-mono`}
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] text-text-4">
            <span>Fenêtre</span>
            <select
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              aria-label="Fenêtre Splunk (jours)"
              className={inputCls}
            >
              {DAYS_OPTIONS.map((d) => (
                <option key={d} value={d}>
                  {d} j
                </option>
              ))}
            </select>
          </label>
        </div>
        <label className="flex flex-col gap-1 text-[11px] text-text-4">
          <span>Recherche (SPL)</span>
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="index=web | stats count by url"
            aria-label="Recherche SPL"
            className={`${inputCls} w-full font-mono`}
          />
        </label>
        <div className="flex flex-wrap items-end gap-2">
          <label className="flex flex-col gap-1 text-[11px] text-text-4">
            <span>Champ URL</span>
            <input
              value={urlField}
              onChange={(e) => setUrlField(e.target.value)}
              placeholder="url"
              aria-label="Champ URL"
              className={`${inputCls} w-28 font-mono`}
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] text-text-4">
            <span>Champ valeur</span>
            <input
              value={valueField}
              onChange={(e) => setValueField(e.target.value)}
              placeholder="count"
              aria-label="Champ valeur"
              className={`${inputCls} w-28 font-mono`}
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] text-text-4">
            <span>Nom métrique</span>
            <input
              value={metricName}
              onChange={(e) => setMetricName(e.target.value)}
              placeholder="splunk_hits"
              aria-label="Nom de la métrique stockée"
              className={`${inputCls} w-36 font-mono`}
            />
          </label>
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
          Échec Splunk : {sync.error.message}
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
