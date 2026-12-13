"use client";

/**
 * T-F-31 — ExportButton.
 *
 * 4 formats : CSV / Excel / JSON / Parquet.
 *
 * Stratégie :
 *   - CSV/JSON < 10 000 lignes côté client (preview/light export) si
 *     la prop `rows` est fournie
 *   - Excel/Parquet OU > 10 000 → délégation backend via redirect
 *     `window.location.assign('/api/.../top-urls?format=...')`. Le
 *     backend Phase 2 (T-B-31) stream la réponse, le navigateur déclenche
 *     le download via `Content-Disposition: attachment`.
 *
 * `xlsx` n'est pas embarqué dans le main bundle (le code Excel reste
 * 100% backend). Si plus tard un export client xlsx est nécessaire,
 * il faudra l'importer dynamiquement à l'intérieur du handler :
 *   `const XLSX = await import("xlsx-populate");`
 */

import { useState } from "react";

import { Button } from "./Button";
import {
  createExportJob,
  pollExportJob,
  type ExportFormat,
  type ExportResource,
} from "@/lib/exportJobs";
import { downloadCsv, rowsToCsv } from "@/lib/export/csv";
import { downloadJson, rowsToJson } from "@/lib/export/json";

export interface ExportButtonProps {
  sessionId: string;
  params: Record<string, unknown>;
  /** Nom du fichier (sans extension). Default "top-urls". */
  filenameBase?: string;
  /** Endpoint backend à utiliser pour le téléchargement (défaut top-urls). */
  endpoint?: string;
  resource?: ExportResource;
  /**
   * Données déjà chargées côté client (typiquement `data?.items`). Si
   * fourni et `length < 10_000`, l'export CSV/JSON est servi sans
   * round-trip backend.
   */
  rows?: Array<Record<string, unknown>>;
}

export const CLIENT_EXPORT_THRESHOLD = 10_000;

export function buildBackendExportUrl(
  sessionId: string,
  endpoint: string,
  params: Record<string, unknown>,
  format: ExportFormat,
): string {
  const qs = new URLSearchParams();
  qs.set("format", format);
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null) continue;
    if (Array.isArray(v)) {
      for (const item of v) qs.append(k, String(item));
    } else {
      qs.set(k, String(v));
    }
  }
  // Path is rewritten by Next to backend.
  const base = `/api/v1/sessions/${encodeURIComponent(sessionId)}${endpoint}`;
  return `${base}?${qs.toString()}`;
}

function resourceFromEndpoint(endpoint: string): ExportResource {
  return endpoint.replace(/^\//, "") as ExportResource;
}

export function ExportButton({
  sessionId,
  params,
  filenameBase = "top-urls",
  endpoint = "/top-urls",
  resource,
  rows,
}: ExportButtonProps) {
  const [busy, setBusy] = useState<ExportFormat | null>(null);
  const [status, setStatus] = useState<string | null>(null);

  const useClientFor = (format: ExportFormat): boolean =>
    (format === "csv" || format === "json") &&
    !!rows &&
    rows.length > 0 &&
    rows.length < CLIENT_EXPORT_THRESHOLD;

  const handleClientCsv = () => {
    if (!rows || rows.length === 0) return;
    setBusy("csv");
    try {
      const csv = rowsToCsv(rows);
      downloadCsv(`${filenameBase}.csv`, csv);
    } finally {
      setBusy(null);
    }
  };

  const handleClientJson = () => {
    if (!rows || rows.length === 0) return;
    setBusy("json");
    try {
      const json = rowsToJson(rows, { pretty: true });
      downloadJson(`${filenameBase}.json`, json);
    } finally {
      setBusy(null);
    }
  };

  const handleBackendDownload = (format: ExportFormat) => {
    setBusy(format);
    const url = buildBackendExportUrl(sessionId, endpoint, params, format);
    if (typeof window !== "undefined") {
      window.location.assign(url);
    }
    // setBusy reset asynchrone : on ne peut pas observer la fin du download.
    setTimeout(() => setBusy(null), 1000);
  };

  const handleAsyncExport = async (format: ExportFormat) => {
    setBusy(format);
    setStatus("Preparation...");
    try {
      const accepted = await createExportJob(sessionId, {
        resource: resource ?? resourceFromEndpoint(endpoint),
        format,
        params,
      });
      window.dispatchEvent(new CustomEvent("logs-analyzer:exports-updated"));
      const job = await pollExportJob(accepted.job_id, {
        intervalMs: 1000,
        onUpdate: (next) =>
          setStatus(`Export ${Math.round(next.progress_pct)}%`),
      });
      if (job.state === "failed") throw new Error(job.error ?? "export failed");
      window.dispatchEvent(new CustomEvent("logs-analyzer:exports-updated"));
      setStatus("Telechargement...");
      if (typeof window !== "undefined") {
        window.location.assign(accepted.download_url);
      }
    } catch {
      setStatus("Export echoue");
    } finally {
      setTimeout(() => {
        setBusy(null);
        setStatus(null);
      }, 1600);
    }
  };

  const handle = (format: ExportFormat) => {
    if (useClientFor(format) && format === "csv") return handleClientCsv();
    if (useClientFor(format) && format === "json") return handleClientJson();
    return handleBackendDownload(format);
  };

  const clientCsvAvailable = useClientFor("csv");
  const clientJsonAvailable = useClientFor("json");

  return (
    <details className="group relative">
      <summary
        className="inline-flex h-7 cursor-pointer select-none items-center gap-1 rounded-md border border-line bg-bg-2 px-2 text-[11px] font-medium text-text-3 hover:text-text-2 [&::-webkit-details-marker]:hidden"
        aria-label="Exporter les résultats"
      >
        Exporter
        <span aria-hidden>{"▾"}</span>
      </summary>
      <div
        role="menu"
        aria-label="Formats d'export"
        className="absolute right-0 z-10 mt-1 flex min-w-[180px] flex-col gap-0.5 rounded-md border border-line bg-bg-2 p-2 shadow-lg"
      >
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => handle("csv")}
          disabled={busy !== null}
          aria-label="Exporter en CSV"
        >
          CSV{clientCsvAvailable ? "" : " (serveur)"}
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => handle("xlsx")}
          disabled={busy !== null}
          aria-label="Exporter en Excel"
        >
          Excel
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => handle("json")}
          disabled={busy !== null}
          aria-label="Exporter en JSON"
        >
          JSON{clientJsonAvailable ? "" : " (serveur)"}
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => handle("parquet")}
          disabled={busy !== null}
          aria-label="Exporter en Parquet"
        >
          Parquet
        </Button>
        <div className="my-1 border-t border-line" />
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => void handleAsyncExport("csv")}
          disabled={busy !== null}
          aria-label="Creer un export CSV en job"
        >
          CSV long
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => void handleAsyncExport("xlsx")}
          disabled={busy !== null}
          aria-label="Creer un export Excel en job"
        >
          Excel long
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => void handleAsyncExport("json")}
          disabled={busy !== null}
          aria-label="Creer un export JSON en job"
        >
          JSON long
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => void handleAsyncExport("parquet")}
          disabled={busy !== null}
          aria-label="Creer un export Parquet en job"
        >
          Parquet long
        </Button>
        {status ? (
          <p className="m-0 px-2 pt-1 text-[11px] text-text-4">{status}</p>
        ) : null}
      </div>
    </details>
  );
}
