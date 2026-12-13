"use client";

/**
 * T-F-06 — Composant de progression d'ingestion async.
 *
 * Affiche en temps réel l'état d'un Job Celery via SSE
 * (`/api/jobs/{id}/stream`). Phases visuelles :
 *
 *   queued  →  running (progress %)  →  done | failed
 *
 * Une fois `done`, appelle `onDone(job)`. Si `failed`, affiche l'erreur.
 */

import { useEffect, useState } from "react";

import { cn } from "@/lib/cn";
import { type Job, streamJob } from "@/lib/api";

interface Props {
  jobId: string;
  onDone?: (job: Job) => void;
  onFailed?: (job: Job) => void;
}

const STATE_TONE: Record<
  Job["state"],
  { dot: string; bar: string; text: string }
> = {
  queued: {
    dot: "bg-blue",
    bar: "bg-blue",
    text: "text-blue",
  },
  running: {
    dot: "bg-cyan",
    bar: "bg-cyan",
    text: "text-cyan",
  },
  done: {
    dot: "bg-emerald",
    bar: "bg-emerald",
    text: "text-emerald",
  },
  failed: {
    dot: "bg-red",
    bar: "bg-red",
    text: "text-red",
  },
};

const STATE_LABEL: Record<Job["state"], string> = {
  queued: "En file d'attente",
  running: "Ingestion en cours",
  done: "Terminé",
  failed: "Échec",
};

export function IngestProgress({ jobId, onDone, onFailed }: Props) {
  const [job, setJob] = useState<Job | null>(null);
  const [streamError, setStreamError] = useState<string | null>(null);

  useEffect(() => {
    const handle = streamJob(
      jobId,
      (j) => setJob(j),
      (j) => {
        if (j.state === "done") onDone?.(j);
        if (j.state === "failed") onFailed?.(j);
      },
    );
    return () => handle.close();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId]);

  useEffect(() => {
    if (job) return;
    const t = setTimeout(() => {
      if (!job) setStreamError("connexion SSE en attente…");
    }, 5000);
    return () => clearTimeout(t);
  }, [job]);

  const state = job?.state ?? "queued";
  const pct = Math.round(job?.progress_pct ?? 0);
  const hits = job?.hits_processed ?? 0;
  const tone = STATE_TONE[state];
  const animate = state === "queued" || state === "running";

  return (
    <div
      role="status"
      aria-live="polite"
      aria-label={`Ingestion ${state}, ${pct}% complété`}
      className="flex flex-col gap-4 rounded-xl border border-line bg-bg-2 p-6"
    >
      <div className="flex items-center gap-3">
        <span
          aria-hidden
          className={cn(
            "h-2 w-2 rounded-full",
            tone.dot,
            animate && "motion-safe:animate-pulse",
          )}
        />
        <div
          className={cn(
            "text-[11px] font-bold uppercase tracking-[0.18em]",
            tone.text,
          )}
        >
          {STATE_LABEL[state]}
        </div>
        <div className="flex-1" />
        <div className="font-mono text-[13px] tabular-nums text-text-3">
          {pct}%
        </div>
      </div>

      <div
        className="h-1 overflow-hidden rounded-sm bg-line"
        role="progressbar"
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className={cn(
            "h-full transition-[width] duration-500 ease-out",
            tone.bar,
          )}
          style={
            // valeur dynamique inévitable (binding numérique direct).
            // Tailwind n'a pas d'utilitaire `w-{0..100%}` arbitrage runtime,
            // donc on garde un attribut style minimal pour cette barre.
            { width: `${pct}%` }
          }
        />
      </div>

      <div className="flex items-center justify-between text-[12px] text-text-3">
        <span>
          {hits.toLocaleString("fr-FR")}{" "}
          <span className="text-text-5">hits ingérés</span>
        </span>
        <span className="font-mono text-[11px] text-text-4">
          job:{jobId.slice(0, 8)}
        </span>
      </div>

      {state === "failed" && job?.error && (
        <div
          role="alert"
          className="rounded-r-md border-l-2 border-red bg-red/20 px-4 py-3 font-mono text-[12px] text-red/90"
        >
          {job.error}
        </div>
      )}

      {streamError && state === "queued" && (
        <div className="text-[11px] text-text-5">{streamError}</div>
      )}
    </div>
  );
}
