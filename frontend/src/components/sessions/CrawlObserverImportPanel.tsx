"use client";

/**
 * Phase B — Panel d'upload d'un export CrawlObserver (.jsonl[.gz]) +
 * liste des imports déjà associés à la session.
 *
 * Le bouton « Réutiliser pour enrichir » re-déclenche
 * POST /enrich-from-crawl pour propager indexable/canonical/depth sur
 * `log_hits` après coup (utile si l'utilisateur avait coché
 * `enrich_logs=false` à l'import).
 */

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRef, useState } from "react";

import { ChartEmptyHint } from "@/components/charts/ChartEmptyHint";
import {
  Button,
  ErrorState,
  Input,
  SectionCard,
  Skeleton,
} from "@/components/ui";
import {
  importFromRemote,
  uploadCrawlObserverExport,
  useCrawlImports,
  useRemoteHealth,
  useRemoteSessions,
  type CrawlImportResponse,
} from "@/hooks/queries/useCrawlObserver";
import { cn } from "@/lib/cn";
import { queryKeys } from "@/lib/queryKeys";

export interface CrawlObserverImportPanelProps {
  sessionId: string;
}

type Mode = "file" | "remote";

export function CrawlObserverImportPanel({
  sessionId,
}: CrawlObserverImportPanelProps) {
  const qc = useQueryClient();
  const fileInput = useRef<HTMLInputElement>(null);
  const [mode, setMode] = useState<Mode>("file");
  const [label, setLabel] = useState("");
  const [externalId, setExternalId] = useState("");
  const [replaceExisting, setReplaceExisting] = useState(true);
  const [enrichLogs, setEnrichLogs] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [lastResult, setLastResult] = useState<CrawlImportResponse | null>(
    null,
  );
  const [error, setError] = useState<string | null>(null);

  const imports = useCrawlImports(sessionId);
  const remoteHealth = useRemoteHealth({ enabled: mode === "remote" });
  const remoteSessions = useRemoteSessions({
    enabled: mode === "remote" && Boolean(remoteHealth.data?.reachable),
    limit: 50,
  });

  async function handleSubmit() {
    setError(null);
    const file = fileInput.current?.files?.[0];
    if (!file) {
      setError("Veuillez choisir un fichier .jsonl ou .jsonl.gz.");
      return;
    }
    setUploading(true);
    try {
      const result = await uploadCrawlObserverExport({
        sessionId,
        file,
        label: label || undefined,
        externalSessionId: externalId || undefined,
        replaceExisting,
        enrichLogs,
      });
      setLastResult(result);
      // Invalide la liste + tout le sous-arbre crawlobserver pour
      // refetch coverage/charts/wastes/orphans après l'import.
      qc.invalidateQueries({
        queryKey: queryKeys.sessions.detail(sessionId),
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setUploading(false);
    }
  }

  async function handleRemoteImport(remoteId: string) {
    setError(null);
    setUploading(true);
    try {
      const result = await importFromRemote({
        sessionId,
        remoteSessionId: remoteId,
        label: label || `Remote import — ${remoteId.slice(0, 8)}`,
        replaceExisting,
        enrichLogs,
      });
      setLastResult(result);
      qc.invalidateQueries({
        queryKey: queryKeys.sessions.detail(sessionId),
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setUploading(false);
    }
  }

  async function handleEnrich() {
    setError(null);
    try {
      const res = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/crawlobserver/enrich-from-crawl`,
        { method: "POST" },
      );
      if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
      qc.invalidateQueries({
        queryKey: queryKeys.sessions.detail(sessionId),
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <SectionCard
        eyebrow="Phase A/C"
        title="Importer un export CrawlObserver"
        description={
          "Deux modes : fichier (upload manuel d'un .jsonl.gz) ou API " +
          "(picker d'une session distante via le client CrawlObserver " +
          "configuré). Les pages crawlées enrichiront automatiquement les " +
          "hits log via le hash URL."
        }
      >
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-1 self-start rounded-md border border-line bg-bg/40 p-1">
            <Button
              variant={mode === "file" ? "primary" : "subtle"}
              size="sm"
              onClick={() => setMode("file")}
            >
              Fichier
            </Button>
            <Button
              variant={mode === "remote" ? "primary" : "subtle"}
              size="sm"
              onClick={() => setMode("remote")}
            >
              API CrawlObserver
            </Button>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="flex flex-col gap-1.5">
              <label
                htmlFor="co-label-shared"
                className="text-[11px] font-semibold uppercase tracking-[0.1em] text-text-3"
              >
                Libellé (optionnel)
              </label>
              <Input
                id="co-label-shared"
                placeholder="ex. Crawl prod 2026-04"
                value={label}
                onChange={(e) => setLabel(e.target.value)}
                maxLength={200}
              />
            </div>
            <div className="flex flex-wrap items-center gap-4 pt-5 text-[12px]">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={replaceExisting}
                  onChange={(e) => setReplaceExisting(e.target.checked)}
                />
                <span>Remplacer imports précédents</span>
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={enrichLogs}
                  onChange={(e) => setEnrichLogs(e.target.checked)}
                />
                <span>Enrichir log_hits</span>
              </label>
            </div>
          </div>

          {mode === "remote" && (
            <RemotePicker
              health={remoteHealth.data}
              healthLoading={remoteHealth.isLoading}
              sessions={remoteSessions.data?.items ?? null}
              sessionsLoading={remoteSessions.isLoading}
              uploading={uploading}
              onImport={handleRemoteImport}
            />
          )}

          {mode === "file" && (
            <div className="flex flex-col gap-3">
              <div className="flex flex-col gap-1.5">
                <label
                  htmlFor="co-file"
                  className="text-[11px] font-semibold uppercase tracking-[0.1em] text-text-3"
                >
                  Fichier (.jsonl ou .jsonl.gz)
                </label>
                <input
                  id="co-file"
                  ref={fileInput}
                  type="file"
                  accept=".jsonl,.gz,application/gzip,application/x-gzip,application/x-ndjson"
                  className="block w-full cursor-pointer rounded-md border border-line bg-bg px-3 py-2 text-[12px] text-text-2 file:mr-3 file:cursor-pointer file:rounded file:border-0 file:bg-line file:px-3 file:py-1 file:text-[11px] file:text-text"
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <label
                  htmlFor="co-ext"
                  className="text-[11px] font-semibold uppercase tracking-[0.1em] text-text-3"
                >
                  External session id (optionnel)
                </label>
                <Input
                  id="co-ext"
                  placeholder="auto-détecté depuis la ligne meta"
                  value={externalId}
                  onChange={(e) => setExternalId(e.target.value)}
                  maxLength={200}
                  monospaced
                />
              </div>
              <div className="flex items-center gap-2">
                <Button
                  variant="primary"
                  size="sm"
                  onClick={handleSubmit}
                  disabled={uploading}
                >
                  {uploading ? "Import en cours…" : "Importer"}
                </Button>
              </div>
            </div>
          )}

          {error && <ErrorState title="Échec de l'import" details={error} />}

          {lastResult && (
            <div className="rounded-md border border-line bg-bg/40 p-3 text-[12px] text-text-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="m-0 font-semibold text-text">Import réussi</p>
                <Link
                  href={`/sessions/${sessionId}/waste/crawl-x-logs`}
                  className="text-[11px] text-blue underline-offset-2 hover:underline"
                >
                  Voir le croisement Crawl × Logs →
                </Link>
              </div>
              <ul className="mt-1 grid grid-cols-2 gap-x-4 gap-y-1 text-text-3 sm:grid-cols-3">
                <li>
                  Pages : <strong>{lastResult.pages.toLocaleString("fr-FR")}</strong>
                </li>
                <li>
                  Liens : <strong>{lastResult.links.toLocaleString("fr-FR")}</strong>
                </li>
                <li>
                  Sitemaps URLs :{" "}
                  <strong>{lastResult.sitemap_urls.toLocaleString("fr-FR")}</strong>
                </li>
                <li>
                  Robots : <strong>{lastResult.robots}</strong>
                </li>
                <li>
                  Sitemaps : <strong>{lastResult.sitemaps}</strong>
                </li>
                <li>
                  Durée : <strong>{lastResult.duration_ms} ms</strong>
                </li>
                {lastResult.invalid_records + lastResult.unknown_records > 0 && (
                  <li>
                    Records ignorés :{" "}
                    <strong>
                      {lastResult.invalid_records + lastResult.unknown_records}
                    </strong>
                  </li>
                )}
              </ul>
              {lastResult.warnings.length > 0 && (
                <details className="mt-2">
                  <summary className="cursor-pointer text-[11px] text-text-4">
                    Warnings ({lastResult.warnings.length})
                  </summary>
                  <ul className="mt-1 space-y-1 font-mono text-[11px] text-text-4">
                    {lastResult.warnings.map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                </details>
              )}
            </div>
          )}
        </div>
      </SectionCard>

      <SectionCard
        eyebrow="Historique"
        title="Imports CrawlObserver de cette session"
      >
        {imports.isLoading ? (
          <Skeleton className="h-[120px] rounded-md" />
        ) : !imports.data || imports.data.length === 0 ? (
          <ChartEmptyHint subject="L'historique des imports CrawlObserver" />
        ) : (
          <div className="flex flex-col gap-3">
            <table
              className="w-full border-collapse text-left"
              aria-label="Imports CrawlObserver"
            >
              <thead>
                <tr className="border-b border-line text-text-5">
                  <th className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]">
                    Importé le
                  </th>
                  <th className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]">
                    Label
                  </th>
                  <th className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]">
                    Session ext.
                  </th>
                  <th className="py-2 text-right text-[10px] font-bold uppercase tracking-[0.14em]">
                    Pages
                  </th>
                  <th className="py-2 text-right text-[10px] font-bold uppercase tracking-[0.14em]">
                    Liens
                  </th>
                  <th className="py-2 text-right text-[10px] font-bold uppercase tracking-[0.14em]">
                    Sitemap URLs
                  </th>
                </tr>
              </thead>
              <tbody>
                {imports.data.map((r) => (
                  <tr key={r.id} className="border-b border-line">
                    <td className="py-2 font-mono text-[11px] text-text-3">
                      {new Date(r.imported_at).toLocaleString("fr-FR", {
                        day: "2-digit",
                        month: "short",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </td>
                    <td className="py-2 text-[12px] text-text-2">
                      {r.label ?? "—"}
                    </td>
                    <td className="py-2 font-mono text-[11px] text-text-4">
                      {r.external_session_id ?? "—"}
                    </td>
                    <td className="py-2 text-right font-mono text-[12px] text-text-2">
                      {r.pages_count.toLocaleString("fr-FR")}
                    </td>
                    <td className="py-2 text-right font-mono text-[12px] text-text-2">
                      {r.links_count.toLocaleString("fr-FR")}
                    </td>
                    <td className="py-2 text-right font-mono text-[12px] text-text-2">
                      {r.sitemap_urls_count.toLocaleString("fr-FR")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div>
              <Button variant="subtle" size="sm" onClick={handleEnrich}>
                Re-enrichir log_hits depuis le crawl
              </Button>
            </div>
          </div>
        )}
      </SectionCard>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Remote picker (Phase C)
// ---------------------------------------------------------------------------

interface RemotePickerProps {
  health: { reachable: boolean; base_url: string; detail: string | null } | undefined;
  healthLoading: boolean;
  sessions:
    | {
        id: string;
        status: string;
        pages_crawled: number;
        seed_urls: string[];
        is_running: boolean;
        finished_at: string | null;
      }[]
    | null;
  sessionsLoading: boolean;
  uploading: boolean;
  onImport: (remoteId: string) => void;
}

function RemotePicker({
  health,
  healthLoading,
  sessions,
  sessionsLoading,
  uploading,
  onImport,
}: RemotePickerProps) {
  if (healthLoading) {
    return <Skeleton className="h-[80px] rounded-md" />;
  }
  if (!health || !health.reachable) {
    return (
      <div
        className={cn(
          "rounded-md border border-amber-2/40 bg-amber-2/5 p-3 text-[12px]",
        )}
      >
        <p className="m-0 font-semibold text-text">
          CrawlObserver injoignable
        </p>
        <p className="m-0 mt-1 text-text-3">
          {health?.detail ??
            "Lancez votre instance locale ou définissez CRAWLOBSERVER_BASE_URL côté backend."}
        </p>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-2">
      <p className="m-0 text-[11px] text-text-4">
        Connecté à <span className="font-mono">{health.base_url}</span>.
      </p>
      {sessionsLoading ? (
        <Skeleton className="h-[160px] rounded-md" />
      ) : !sessions || sessions.length === 0 ? (
        <p className="rounded-md border border-line bg-bg/40 p-4 text-[12px] text-text-3">
          Aucune session distante disponible.
        </p>
      ) : (
        <table className="w-full border-collapse text-left">
          <thead>
            <tr className="border-b border-line text-text-5">
              <th className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]">
                ID
              </th>
              <th className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]">
                Statut
              </th>
              <th className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]">
                Seed
              </th>
              <th className="py-2 text-right text-[10px] font-bold uppercase tracking-[0.14em]">
                Pages
              </th>
              <th className="py-2 text-right text-[10px] font-bold uppercase tracking-[0.14em]">
                Action
              </th>
            </tr>
          </thead>
          <tbody>
            {sessions.map((s) => (
              <tr key={s.id} className="border-b border-line">
                <td className="py-2 font-mono text-[11px] text-text-2">
                  {s.id.slice(0, 12)}…
                </td>
                <td className="py-2 text-[12px]">
                  {s.is_running ? (
                    <span className="text-amber-3">⏵ {s.status}</span>
                  ) : (
                    <span className="text-text-3">{s.status}</span>
                  )}
                </td>
                <td className="ui-mono max-w-0 overflow-hidden text-ellipsis whitespace-nowrap pr-3 text-[11px] text-text-3">
                  <span title={s.seed_urls.join(", ")}>
                    {s.seed_urls[0] ?? "—"}
                  </span>
                </td>
                <td className="py-2 text-right font-mono text-[12px] text-text-2">
                  {s.pages_crawled.toLocaleString("fr-FR")}
                </td>
                <td className="py-2 text-right">
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={uploading || s.is_running}
                    onClick={() => onImport(s.id)}
                  >
                    Importer
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
