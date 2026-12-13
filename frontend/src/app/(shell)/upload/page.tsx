"use client";

/**
 * Upload async — version multi-fichiers.
 *
 * Workflow :
 *   1. Création de la session (POST /api/sessions).
 *   2. Pour chaque fichier sélectionné, séquentiellement :
 *      a. Upload via XHR (avec progress par fichier).
 *      b. POST /upload retourne 202 + job_id.
 *      c. Poll /api/jobs/{job_id} jusqu'à done|failed.
 *      Le 1er fichier passe en ``mode=replace``, les suivants en
 *      ``mode=append`` pour accumuler dans la même session.
 *   3. À la fin, redirige vers /sessions/{id}.
 *
 * Drag-and-drop accepté (fichier unique, multi-fichiers ou dossier
 * entier via ``webkitdirectory``). Validation taille client-side.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";

import { Button, Input } from "@/components/ui";
import { UploadPreviewCard } from "@/components/upload/UploadPreviewCard";
import { cn } from "@/lib/cn";
import { createSession, pollJob } from "@/lib/api";

const MAX_BYTES_PER_FILE = 2 * 1024 * 1024 * 1024; // 2 GB

type Phase = "form" | "running" | "done";

interface FileStatus {
  file: File;
  state: "queued" | "uploading" | "ingesting" | "done" | "failed";
  uploadPct: number;
  error?: string;
  hits?: number;
}

// Phase 5.2 étape 3 — overrides d'ingestion. "" = réglage serveur.
const TZ_OPTIONS = [
  { value: "", label: "Défaut serveur" },
  { value: "UTC", label: "UTC" },
  { value: "Europe/Paris", label: "Europe/Paris (DST)" },
  { value: "Europe/London", label: "Europe/London (DST)" },
  { value: "America/New_York", label: "America/New_York (DST)" },
  { value: "+01:00", label: "Offset fixe +01:00" },
  { value: "+02:00", label: "Offset fixe +02:00" },
] as const;

const RT_UNIT_OPTIONS = [
  { value: "", label: "Défaut serveur (auto)" },
  { value: "us", label: "Microsecondes — Apache %D" },
  { value: "ms", label: "Millisecondes" },
  { value: "s", label: "Secondes — Nginx $request_time / %T" },
] as const;

export default function UploadPage() {
  const router = useRouter();
  const [label, setLabel] = useState("");
  const [siteUrl, setSiteUrl] = useState("https://");
  const [tzOverride, setTzOverride] = useState("");
  const [rtUnit, setRtUnit] = useState("");
  const [files, setFiles] = useState<FileStatus[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [phase, setPhase] = useState<Phase>("form");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [isDragOver, setDragOver] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const folderInputRef = useRef<HTMLInputElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(
    () => () => {
      abortRef.current?.abort();
    },
    [],
  );

  const handleFiles = useCallback((list: FileList | File[] | null) => {
    setError(null);
    if (!list) {
      setFiles([]);
      return;
    }
    const arr = Array.from(list);
    if (arr.length === 0) {
      setFiles([]);
      return;
    }
    const oversized = arr.find((f) => f.size > MAX_BYTES_PER_FILE);
    if (oversized) {
      setError(
        `Fichier ${oversized.name} trop gros (${formatBytes(oversized.size)} > limite ${formatBytes(MAX_BYTES_PER_FILE)}).`,
      );
      return;
    }
    // Filtre les fichiers vides ou caches (.DS_Store, etc.)
    const cleaned = arr.filter(
      (f) => f.size > 0 && !f.name.startsWith(".") && !f.name.startsWith("~"),
    );
    if (cleaned.length === 0) {
      setError("Aucun fichier exploitable dans la selection.");
      return;
    }
    cleaned.sort((a, b) => a.name.localeCompare(b.name));
    setFiles(
      cleaned.map((f) => ({
        file: f,
        state: "queued",
        uploadPct: 0,
      })),
    );
  }, []);

  const onDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragOver(false);
      handleFiles(e.dataTransfer.files ?? null);
    },
    [handleFiles],
  );

  function updateFile(index: number, patch: Partial<FileStatus>) {
    setFiles((prev) =>
      prev.map((f, i) => (i === index ? { ...f, ...patch } : f)),
    );
  }

  /**
   * Upload + ingestion d'un fichier. Retourne "done" ou "failed" ;
   * propage l'annulation. Partagé entre le run initial et le retry
   * par fichier (phase 5.3).
   */
  async function processOneFile(
    sid: string,
    i: number,
    mode: "replace" | "append" | "dedup",
    signal: AbortSignal,
  ): Promise<"done" | "failed"> {
    const fs = files[i]!;
    updateFile(i, { state: "uploading", uploadPct: 0, error: undefined });
    try {
      const accepted = await uploadLogsWithMode(
        sid,
        fs.file,
        mode,
        { timezone: tzOverride, responseTimeUnit: rtUnit },
        (loaded, total) => {
          updateFile(i, {
            uploadPct: Math.round((loaded / total) * 100),
          });
        },
        signal,
      );

      updateFile(i, { state: "ingesting", uploadPct: 100 });

      const job = await pollJob(accepted.job_id, {
        intervalMs: 1000,
        signal,
      });

      if (job.state === "failed") {
        updateFile(i, {
          state: "failed",
          error: job.error ?? "ingest failed",
        });
        return "failed";
      }
      updateFile(i, { state: "done", hits: job.hits_processed });
      return "done";
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      if (/aborted/i.test(msg)) throw e;
      updateFile(i, { state: "failed", error: msg });
      return "failed";
    }
  }

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!label || !siteUrl || files.length === 0) {
      setError("Tous les champs sont requis (label, site URL, fichier(s)).");
      return;
    }
    setError(null);
    setPhase("running");

    const controller = new AbortController();
    abortRef.current = controller;
    let createdSessionId: string | null = null;

    try {
      const session = await createSession({ label, site_url: siteUrl });
      createdSessionId = session.id;
      setSessionId(session.id);

      let failures = 0;
      for (let i = 0; i < files.length; i++) {
        if (controller.signal.aborted) {
          throw new Error("aborted by user");
        }
        // 1er fichier en mode=replace, les suivants en mode=append.
        const mode = i === 0 ? "replace" : "append";
        const outcome = await processOneFile(
          session.id,
          i,
          mode,
          controller.signal,
        );
        if (outcome === "failed") failures += 1;
      }

      setPhase("done");
      // Phase 5.3 — en cas d'échec, on reste sur la page : l'utilisateur
      // peut relancer fichier par fichier au lieu de tout refaire.
      if (failures === 0) {
        setTimeout(() => {
          if (createdSessionId) router.push(`/sessions/${createdSessionId}`);
        }, 800);
      }
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(/aborted/i.test(msg) ? null : msg);
      setPhase("form");
    } finally {
      abortRef.current = null;
    }
  }

  /** Phase 5.3 — relance uniquement les fichiers en échec (mode append). */
  async function retryFailed() {
    if (!sessionId) return;
    const indices = files
      .map((f, i) => (f.state === "failed" ? i : -1))
      .filter((i) => i >= 0);
    if (indices.length === 0) return;

    setPhase("running");
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      let failures = 0;
      for (const i of indices) {
        if (controller.signal.aborted) break;
        const outcome = await processOneFile(
          sessionId,
          i,
          "append",
          controller.signal,
        );
        if (outcome === "failed") failures += 1;
      }
      setPhase("done");
      if (failures === 0 && !controller.signal.aborted) {
        setTimeout(() => router.push(`/sessions/${sessionId}`), 800);
      }
    } catch {
      setPhase("done");
    } finally {
      abortRef.current = null;
    }
  }

  function cancelUpload() {
    abortRef.current?.abort();
    setPhase("form");
  }

  const totalBytes = files.reduce((sum, f) => sum + f.file.size, 0);
  const completed = files.filter((f) => f.state === "done").length;
  const failed = files.filter((f) => f.state === "failed").length;

  return (
    <div className="fade-up mx-auto w-full max-w-[760px] px-[30px] py-[26px]">
      <div className="flex flex-col gap-5">
        <header>
          <Link href="/sessions" className="back-link">
            ← Sessions
          </Link>
          <h1 className="m-0 mb-1 text-[20px] font-bold tracking-[-0.02em] text-text">
            Nouvelle session
          </h1>
          <p className="m-0 text-[12.5px] leading-relaxed text-text-3">
            Importez des fichiers de logs serveur : le format, la timezone et
            les bots sont détectés automatiquement. Apache, Nginx, JSON line,
            Cloudflare — gzip / zip / rar acceptés.
          </p>
        </header>

        {phase === "form" && (
          <form
            onSubmit={handleSubmit}
            className="relative flex flex-col gap-5 overflow-hidden rounded-[10px] border border-line bg-bg-2 p-5"
          >

            <FieldLabel htmlFor="label">Label de la session</FieldLabel>
            <Input
              id="label"
              type="text"
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              placeholder="ex: example.com — mars-avril 2026"
              maxLength={200}
              required
              className="-mt-3"
            />

            <FieldLabel htmlFor="site_url">Site analysé (URL)</FieldLabel>
            <Input
              id="site_url"
              type="url"
              value={siteUrl}
              onChange={(e) => setSiteUrl(e.target.value)}
              placeholder="https://example.fr"
              monospaced
              required
              className="-mt-3"
            />

            <FieldLabel>Fichiers de logs</FieldLabel>
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={onDrop}
              onClick={() => fileInputRef.current?.click()}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  fileInputRef.current?.click();
                }
              }}
              role="button"
              tabIndex={0}
              aria-label="Glissez des fichiers de logs ici ou cliquez pour parcourir"
              className={cn(
                "-mt-3 cursor-pointer rounded-[9px] border-[1.5px] border-dashed px-5 py-[34px] text-center",
                "transition-[border-color,background] duration-150",
                "focus-visible:outline-none focus-visible:border-blue focus-visible:ring-2 focus-visible:ring-blue/25",
                isDragOver
                  ? "border-blue bg-[#F6F8FD]"
                  : "border-[#C4CEDC] bg-bg-3 hover:border-blue hover:bg-[#F6F8FD]",
              )}
            >
              <input
                ref={fileInputRef}
                type="file"
                multiple
                accept=".log,.txt,.gz,.gzip,.json,.ndjson,.zip,.rar"
                onChange={(e) => handleFiles(e.target.files)}
                className="hidden"
              />
              <input
                ref={folderInputRef}
                type="file"
                onChange={(e) => handleFiles(e.target.files)}
                className="hidden"
                // @ts-expect-error -- webkitdirectory n'est pas dans les types React
                webkitdirectory=""
                directory=""
              />
              {files.length > 0 ? (
                <div className="text-text">
                  <div className="ui-mono mb-1 text-[13px]">
                    {files.length} fichier{files.length > 1 ? "s" : ""}{" "}
                    selectionne{files.length > 1 ? "s" : ""}
                  </div>
                  <div className="text-[11px] text-text-4">
                    Total : {formatBytes(totalBytes)} — cliquez pour modifier
                  </div>
                  <ul className="mt-3 max-h-[120px] space-y-0.5 overflow-y-auto text-left text-[11px] text-text-3">
                    {files.slice(0, 10).map((f, i) => (
                      <li key={i} className="font-mono truncate">
                        {f.file.name} · {formatBytes(f.file.size)}
                      </li>
                    ))}
                    {files.length > 10 && (
                      <li className="italic text-text-5">
                        … et {files.length - 10} autre(s)
                      </li>
                    )}
                  </ul>
                </div>
              ) : (
                <div className="text-text-3">
                  <div className="mb-1 text-[14px]">
                    Glissez fichiers ou dossier ici, ou cliquez pour parcourir
                  </div>
                  <div className="text-[11px] text-text-5">
                    Apache · Nginx · JSON line · Cloudflare · gzip / zip /
                    rar OK · max 2 Go par fichier
                  </div>
                </div>
              )}
            </div>

            {files.length > 0 && files[0] && (
              <UploadPreviewCard file={files[0].file} />
            )}

            {files.length > 0 && (
              <div className="flex flex-wrap gap-4">
                <label className="flex flex-col gap-1 text-[10px] font-bold uppercase tracking-[0.18em] text-text-4">
                  Fuseau des lignes sans offset
                  <select
                    value={tzOverride}
                    onChange={(e) => setTzOverride(e.target.value)}
                    className="rounded border border-line bg-bg-2 px-2 py-1.5 text-[13px] font-normal normal-case tracking-normal text-text"
                  >
                    {TZ_OPTIONS.map((o) => (
                      <option key={o.value} value={o.value}>
                        {o.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="flex flex-col gap-1 text-[10px] font-bold uppercase tracking-[0.18em] text-text-4">
                  Unité du temps de réponse
                  <select
                    value={rtUnit}
                    onChange={(e) => setRtUnit(e.target.value)}
                    className="rounded border border-line bg-bg-2 px-2 py-1.5 text-[13px] font-normal normal-case tracking-normal text-text"
                  >
                    {RT_UNIT_OPTIONS.map((o) => (
                      <option key={o.value} value={o.value}>
                        {o.label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            )}

            <div className="-mt-3 flex flex-wrap gap-2 text-[11px]">
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="rounded border border-line px-3 py-1.5 text-text-3 hover:border-line-2 hover:text-text-2"
              >
                Choisir des fichiers…
              </button>
              <button
                type="button"
                onClick={() => folderInputRef.current?.click()}
                className="rounded border border-line px-3 py-1.5 text-text-3 hover:border-line-2 hover:text-text-2"
              >
                Choisir un dossier…
              </button>
              {files.length > 0 && (
                <button
                  type="button"
                  onClick={() => setFiles([])}
                  className="rounded border border-line px-3 py-1.5 text-text-4 hover:border-red-2 hover:text-red"
                >
                  Vider la selection
                </button>
              )}
            </div>

            {error && (
              <div role="alert" className="form-error">
                <div className="form-error-tag">Erreur</div>
                <p className="ui-mono m-0 text-[13px] text-red/90">{error}</p>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
              <span className="text-[12px] text-text-4">
                {files.length > 0
                  ? `Ingestion sequentielle de ${files.length} fichier(s).`
                  : "L'analyse demarre des la fin de l'upload."}
              </span>
              <div className="flex gap-2.5">
                <Button asChild variant="ghost">
                  <Link href="/sessions">Annuler</Link>
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  disabled={files.length === 0}
                >
                  Lancer l&apos;analyse <span aria-hidden>→</span>
                </Button>
              </div>
            </div>
          </form>
        )}

        {phase === "running" && (
          <div
            role="status"
            aria-live="polite"
            className="flex flex-col gap-4 rounded-xl border border-line bg-bg-2 p-6"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-[11px] font-bold uppercase tracking-[0.18em] text-blue">
                Ingestion {completed}/{files.length} termine(s)
                {failed > 0 ? ` · ${failed} echec(s)` : ""}
              </div>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={cancelUpload}
              >
                Annuler
              </Button>
            </div>

            <ul className="flex flex-col gap-2">
              {files.map((fs, i) => (
                <FileRow key={i} fs={fs} />
              ))}
            </ul>
          </div>
        )}

        {phase === "done" && sessionId && (
          <div
            role="status"
            className="flex flex-col gap-3 rounded-xl border border-line bg-bg-2 p-6"
          >
            <div
              className={cnDone(failed > 0)}
            >
              {failed > 0 ? "Termine avec des echecs" : "Termine"}
            </div>
            <p className="m-0 text-[13px] text-text-2">
              {completed} fichier(s) traite(s)
              {failed > 0
                ? `, ${failed} echec(s).`
                : ". Redirection en cours…"}
            </p>
            {failed > 0 && (
              <>
                <ul className="flex flex-col gap-2">
                  {files.map((fs, i) =>
                    fs.state === "failed" ? <FileRow key={i} fs={fs} /> : null,
                  )}
                </ul>
                <div className="flex flex-wrap gap-2.5">
                  <Button type="button" variant="primary" onClick={retryFailed}>
                    Reessayer {failed} fichier(s) en echec
                  </Button>
                  <Button asChild variant="ghost">
                    <Link href={`/sessions/${sessionId}`}>
                      Continuer vers la session
                    </Link>
                  </Button>
                </div>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function FileRow({ fs }: { fs: FileStatus }) {
  const tone =
    fs.state === "done"
      ? "border-emerald/40"
      : fs.state === "failed"
        ? "border-red-2/40 bg-red/5"
        : "border-line";
  return (
    <li className={cn("flex flex-col gap-1.5 rounded border p-3", tone)}>
      <div className="flex items-center justify-between gap-3 text-[12px]">
        <span className="ui-mono truncate text-text-2">{fs.file.name}</span>
        <span className="font-mono text-[11px] text-text-4">
          {formatBytes(fs.file.size)} · {labelFor(fs.state)}
          {fs.state === "uploading" ? ` ${fs.uploadPct}%` : ""}
          {fs.state === "done" && fs.hits != null
            ? ` · ${fs.hits.toLocaleString("fr-FR")} hits`
            : ""}
        </span>
      </div>
      {(fs.state === "uploading" || fs.state === "ingesting") && (
        <div className="h-1 overflow-hidden rounded-sm bg-line">
          <div
            className={cn(
              "h-full transition-[width] duration-200 ease-out",
              fs.state === "uploading" ? "bg-blue" : "bg-cyan",
            )}
            style={{
              width: fs.state === "ingesting" ? "100%" : `${fs.uploadPct}%`,
            }}
          />
        </div>
      )}
      {fs.error && (
        <p className="m-0 font-mono text-[10px] text-red/90">{fs.error}</p>
      )}
    </li>
  );
}

function labelFor(state: FileStatus["state"]): string {
  return {
    queued: "en attente",
    uploading: "upload",
    ingesting: "ingest",
    done: "termine",
    failed: "echec",
  }[state];
}

function FieldLabel({
  htmlFor,
  children,
}: {
  htmlFor?: string;
  children: React.ReactNode;
}) {
  return (
    <label
      htmlFor={htmlFor}
      className="block text-[10px] font-bold uppercase tracking-[0.18em] text-text-4"
    >
      {children}
    </label>
  );
}

function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 ** 2) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 ** 3) return `${(n / 1024 ** 2).toFixed(1)} MB`;
  return `${(n / 1024 ** 3).toFixed(2)} GB`;
}

function cnDone(hasFailures: boolean): string {
  return hasFailures
    ? "text-[11px] font-bold uppercase tracking-[0.18em] text-amber"
    : "text-[11px] font-bold uppercase tracking-[0.18em] text-emerald";
}

/**
 * Phase 5.3 — au-delà de ce seuil, on passe par l'upload résumable
 * (chunks + reprise après rupture). En dessous, le POST multipart
 * mono-requête reste plus économique (1 requête vs 3+).
 */
const RESUMABLE_THRESHOLD_BYTES = 8 * 1024 * 1024;

async function uploadLogsWithMode(
  sessionId: string,
  file: File,
  mode: "replace" | "append" | "dedup",
  overrides: { timezone?: string; responseTimeUnit?: string },
  onProgress?: (loaded: number, total: number) => void,
  signal?: AbortSignal,
) {
  if (file.size > RESUMABLE_THRESHOLD_BYTES) {
    const { uploadFileResumable } = await import("@/lib/resumableUploader");
    const body = await uploadFileResumable(sessionId, file, {
      mode,
      timezone: overrides.timezone || undefined,
      responseTimeUnit: overrides.responseTimeUnit || undefined,
      onProgress,
      signal,
    });
    return body as { job_id: string; session_id: string };
  }
  const { uploadFile } = await import("@/lib/uploader");
  const params = new URLSearchParams({ mode });
  // Phase 5.2 étape 3 — choix du wizard ; "" = réglage serveur (omis).
  if (overrides.timezone) params.set("timezone", overrides.timezone);
  if (overrides.responseTimeUnit) {
    params.set("response_time_unit", overrides.responseTimeUnit);
  }
  const url = `/api/v1/sessions/${encodeURIComponent(sessionId)}/upload?${params.toString()}`;
  const body = await uploadFile(url, file, "file", { onProgress, signal });
  return body as { job_id: string; session_id: string };
}
