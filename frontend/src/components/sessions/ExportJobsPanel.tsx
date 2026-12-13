"use client";

import { useEffect, useMemo } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";

import { Button, Skeleton } from "@/components/ui";
import {
  deleteExportJob,
  listExportJobs,
  retryExportJob,
  type ExportJob,
} from "@/lib/exportJobs";
import { queryKeys } from "@/lib/queryKeys";

interface ExportJobsPanelProps {
  sessionId: string;
}

const STATE_LABEL: Record<ExportJob["state"], string> = {
  queued: "En attente",
  running: "En cours",
  done: "Pret",
  failed: "Echec",
};

const STATE_CLASS: Record<ExportJob["state"], string> = {
  queued: "border-amber/40 bg-amber/10 text-amber",
  running: "border-blue/40 bg-blue/10 text-blue",
  done: "border-emerald/40 bg-emerald/10 text-emerald",
  failed: "border-red/40 bg-red/10 text-red",
};

function formatDate(value: string): string {
  return new Date(value).toLocaleString("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function downloadHref(sessionId: string, jobId: string): string {
  return `/api/v1/sessions/${encodeURIComponent(
    sessionId,
  )}/exports/${encodeURIComponent(jobId)}/download`;
}

export function ExportJobsPanel({ sessionId }: ExportJobsPanelProps) {
  const query = useQuery({
    queryKey: queryKeys.jobs.list({ sessionId, kind: "export" }),
    queryFn: () => listExportJobs(50),
    select: (page) =>
      page.items
        .filter((job) => job.kind === "export" && job.session_id === sessionId)
        .slice(0, 8),
    staleTime: 15_000,
    refetchInterval: 10_000,
  });
  const retryMutation = useMutation({
    mutationFn: (jobId: string) => retryExportJob(sessionId, jobId),
    onSuccess: () => {
      window.dispatchEvent(new CustomEvent("logs-analyzer:exports-updated"));
      void query.refetch();
    },
  });
  const deleteMutation = useMutation({
    mutationFn: (jobId: string) => deleteExportJob(sessionId, jobId),
    onSuccess: () => {
      window.dispatchEvent(new CustomEvent("logs-analyzer:exports-updated"));
      void query.refetch();
    },
  });

  useEffect(() => {
    const refresh = () => void query.refetch();
    window.addEventListener("logs-analyzer:exports-updated", refresh);
    return () =>
      window.removeEventListener("logs-analyzer:exports-updated", refresh);
  }, [query]);

  const jobs = query.data ?? [];
  const hasRunning = useMemo(
    () => jobs.some((job) => job.state === "queued" || job.state === "running"),
    [jobs],
  );
  const busyJobId = retryMutation.isPending
    ? retryMutation.variables
    : deleteMutation.isPending
      ? deleteMutation.variables
      : null;

  if (query.isLoading) {
    return <Skeleton className="h-[150px] rounded-md" />;
  }

  if (query.isError) {
    return (
      <div className="rounded-md border border-red/30 bg-red/10 p-3 text-[12px] text-red">
        Impossible de charger les exports.
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-3">
        <p className="m-0 text-[12px] text-text-3">
          {jobs.length > 0
            ? `${jobs.length} export${jobs.length > 1 ? "s" : ""} recent${jobs.length > 1 ? "s" : ""}`
            : "Aucun export long pour cette session."}
          {hasRunning ? " - rafraichissement automatique" : ""}
        </p>
        <Button
          type="button"
          size="sm"
          variant="ghost"
          onClick={() => void query.refetch()}
          disabled={query.isFetching}
        >
          Actualiser
        </Button>
      </div>

      {jobs.length > 0 ? (
        <ul className="m-0 flex list-none flex-col divide-y divide-line rounded-md border border-line bg-bg p-0">
          {jobs.map((job) => (
            <li
              key={job.id}
              className="grid grid-cols-[1fr_auto] items-center gap-3 px-3 py-2.5"
            >
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="ui-mono truncate text-[12px] font-semibold text-text">
                    {job.file_name ?? `export-${job.id.slice(0, 8)}`}
                  </span>
                  <span
                    className={`rounded border px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-[0.12em] ${STATE_CLASS[job.state]}`}
                  >
                    {STATE_LABEL[job.state]}
                  </span>
                </div>
                <div className="mt-1 flex flex-wrap gap-2 text-[11px] text-text-4">
                  <span>{formatDate(job.created_at)}</span>
                  <span>{Math.round(job.progress_pct)}%</span>
                  {job.hits_processed > 0 ? (
                    <span>{job.hits_processed.toLocaleString("fr-FR")} lignes</span>
                  ) : null}
                  {job.error ? <span className="text-red">{job.error}</span> : null}
                </div>
              </div>
              <div className="flex flex-wrap justify-end gap-2">
                {job.state === "failed" ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="subtle"
                    onClick={() => retryMutation.mutate(job.id)}
                    disabled={busyJobId === job.id}
                  >
                    Relancer
                  </Button>
                ) : null}
                {job.state === "done" ? (
                  <Button asChild size="sm" variant="subtle">
                    <a href={downloadHref(sessionId, job.id)}>Telecharger</a>
                  </Button>
                ) : null}
                {job.state === "done" || job.state === "failed" ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => deleteMutation.mutate(job.id)}
                    disabled={busyJobId === job.id}
                  >
                    Supprimer
                  </Button>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
