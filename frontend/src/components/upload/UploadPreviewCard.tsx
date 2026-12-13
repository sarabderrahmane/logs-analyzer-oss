"use client";

/**
 * Phase 5.2 étape 2 — carte de preview avant ingestion.
 *
 * À la sélection d'un fichier, envoie son début à `POST /ingest/preview`
 * et affiche : format détecté, score qualité (taux d'erreur de parsing),
 * échantillon de hits, télémétrie timezone (offsets vs lignes naïves),
 * unité TTFB détectée et période estimée — AVANT de lancer l'ingestion.
 *
 * Découpage envoyé :
 * - texte (.log/.txt/.json/.ndjson) : les 2 premiers Mo suffisent ;
 * - .gz : fichier entier si ≤ 8 Mo (un gzip tronqué est indécodable) ;
 * - .zip/.rar : pas de preview (extraction côté serveur à l'ingestion).
 */
import { useEffect, useState } from "react";

const TEXT_SLICE_BYTES = 2 * 1024 * 1024;
const GZ_MAX_PREVIEW_BYTES = 8 * 1024 * 1024;

interface PreviewHit {
  ts: string;
  method: string;
  url_path: string;
  status: number;
  response_time_ms: number;
  user_agent: string;
}

export interface PreviewData {
  format: string;
  lines_read: number;
  parsed: number;
  parse_errors: number;
  error_rate: number;
  truncated: boolean;
  sample: PreviewHit[];
  window_start: string | null;
  window_end: string | null;
  timezone_offsets_seen: string[];
  timezone_naive_lines: number;
  timezone_assumed: string;
  response_time_unit_detected: string;
}

type State =
  | { kind: "loading" }
  | { kind: "skipped"; reason: string }
  | { kind: "error"; message: string }
  | { kind: "ready"; data: PreviewData };

function previewPayload(file: File): Blob | null {
  const name = file.name.toLowerCase();
  if (name.endsWith(".zip") || name.endsWith(".rar")) return null;
  if (name.endsWith(".gz") || name.endsWith(".gzip")) {
    return file.size <= GZ_MAX_PREVIEW_BYTES ? file : null;
  }
  return file.slice(0, TEXT_SLICE_BYTES);
}

const UNIT_LABELS: Record<string, string> = {
  us: "microsecondes (Apache %D)",
  s: "secondes (Nginx $request_time)",
  mixed: "mixte — vérifier APACHE_RESPONSE_TIME_UNIT",
  none: "absent",
};

export function UploadPreviewCard({ file }: { file: File }) {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const payload = previewPayload(file);
    if (payload === null) {
      setState({
        kind: "skipped",
        reason: file.name.toLowerCase().endsWith(".gz")
          ? "Archive gzip trop volumineuse pour la preview — l'ingestion la traitera normalement."
          : "Preview indisponible pour les archives zip/rar — extraction côté serveur à l'ingestion.",
      });
      return;
    }
    setState({ kind: "loading" });
    const controller = new AbortController();
    const form = new FormData();
    form.append("file", payload, file.name);
    fetch("/api/v1/ingest/preview", {
      method: "POST",
      body: form,
      signal: controller.signal,
    })
      .then(async (res) => {
        if (!res.ok) {
          const body = (await res.json().catch(() => null)) as {
            message?: string;
            detail?: string;
          } | null;
          setState({
            kind: "error",
            message: body?.message ?? body?.detail ?? `Preview refusée (${res.status}).`,
          });
          return;
        }
        setState({ kind: "ready", data: (await res.json()) as PreviewData });
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setState({ kind: "error", message: "Backend injoignable pour la preview." });
        }
      });
    return () => controller.abort();
  }, [file]);

  if (state.kind === "loading") {
    return (
      <div className="rounded-md border border-line bg-bg-2 p-4 text-[12px] italic text-text-3">
        Analyse de {file.name}…
      </div>
    );
  }
  if (state.kind === "skipped") {
    return (
      <div className="rounded-md border border-line bg-bg-2 p-4 text-[12px] text-text-3">
        {state.reason}
      </div>
    );
  }
  if (state.kind === "error") {
    return (
      <div
        role="alert"
        className="rounded-md border border-amber/40 bg-amber/10 p-4 text-[12px] text-amber"
      >
        Preview impossible : {state.message}
      </div>
    );
  }

  const d = state.data;
  const unknownFormat = d.format === "unknown";
  const errorPct = d.error_rate * 100;
  const qualityTone =
    unknownFormat || errorPct >= 10
      ? "text-red"
      : errorPct > 0
        ? "text-amber"
        : "text-emerald";

  return (
    <section
      aria-label={`Preview de ${file.name}`}
      className="flex flex-col gap-3 rounded-md border border-line bg-bg-2 p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[10px] font-bold uppercase tracking-[0.18em] text-text-4">
          Preview · {file.name}
        </span>
        <span
          className={`rounded px-2 py-0.5 text-[10px] font-bold ${
            unknownFormat
              ? "bg-red/20 text-red"
              : "bg-emerald/15 text-emerald"
          }`}
        >
          {unknownFormat ? "FORMAT NON RECONNU" : d.format}
        </span>
      </div>

      {unknownFormat ? (
        <p role="alert" className="m-0 text-[12px] text-red">
          Aucune des {d.lines_read} premières lignes ne correspond à un format
          supporté (Apache combined, Nginx, JSON line, Cloudflare).
          L&apos;ingestion échouera — vérifier le fichier.
        </p>
      ) : (
        <>
          <dl className="m-0 grid grid-cols-2 gap-x-4 gap-y-1 text-[12px] sm:grid-cols-4">
            <div>
              <dt className="text-[10px] uppercase tracking-wider text-text-4">
                Qualité
              </dt>
              <dd className={`m-0 font-mono font-bold ${qualityTone}`}>
                {d.parsed}/{d.parsed + d.parse_errors} lignes
                {errorPct > 0 ? ` (${errorPct.toFixed(1)}% erreurs)` : ""}
              </dd>
            </div>
            <div>
              <dt className="text-[10px] uppercase tracking-wider text-text-4">
                Période estimée
              </dt>
              <dd className="m-0 font-mono text-text-2">
                {d.window_start && d.window_end
                  ? `${d.window_start.slice(0, 10)} → ${d.window_end.slice(0, 10)}`
                  : "—"}
              </dd>
            </div>
            <div>
              <dt className="text-[10px] uppercase tracking-wider text-text-4">
                Fuseau horaire
              </dt>
              <dd className="m-0 font-mono text-text-2">
                {d.timezone_offsets_seen.length > 0
                  ? d.timezone_offsets_seen.join(", ")
                  : `assumé ${d.timezone_assumed}`}
              </dd>
            </div>
            <div>
              <dt className="text-[10px] uppercase tracking-wider text-text-4">
                Temps de réponse
              </dt>
              <dd className="m-0 font-mono text-text-2">
                {UNIT_LABELS[d.response_time_unit_detected] ??
                  d.response_time_unit_detected}
              </dd>
            </div>
          </dl>

          {d.timezone_naive_lines > 0 && (
            <p className="m-0 text-[11px] text-amber">
              {d.timezone_naive_lines} ligne(s) sans fuseau : le fuseau
              serveur « {d.timezone_assumed} » sera appliqué
              (DEFAULT_LOG_TIMEZONE).
            </p>
          )}
          {errorPct >= 10 && (
            <p role="alert" className="m-0 text-[11px] text-red">
              Taux d&apos;erreur ≥ 10 % : l&apos;ingestion sera refusée en
              l&apos;état.
            </p>
          )}

          {d.sample.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-[11px]">
                <caption className="sr-only">
                  Échantillon des premières lignes parsées
                </caption>
                <thead>
                  <tr className="text-[10px] uppercase tracking-wider text-text-4">
                    <th className="py-1 pr-3 font-semibold">Timestamp (UTC)</th>
                    <th className="py-1 pr-3 font-semibold">Méthode</th>
                    <th className="py-1 pr-3 font-semibold">URL</th>
                    <th className="py-1 pr-3 font-semibold">Statut</th>
                    <th className="py-1 font-semibold">TTFB</th>
                  </tr>
                </thead>
                <tbody className="font-mono text-text-2">
                  {d.sample.slice(0, 5).map((h, i) => (
                    <tr key={i} className="border-t border-line">
                      <td className="py-1 pr-3 whitespace-nowrap">
                        {h.ts.replace("T", " ").slice(0, 19)}
                      </td>
                      <td className="py-1 pr-3">{h.method}</td>
                      <td className="max-w-[280px] truncate py-1 pr-3">
                        {h.url_path}
                      </td>
                      <td className="py-1 pr-3">{h.status}</td>
                      <td className="py-1">{h.response_time_ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}
