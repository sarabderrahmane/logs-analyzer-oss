"use client";

import { useState } from "react";

import { Button } from "@/components/ui";
import {
  type ExportSchedule,
  EXPORT_FORMAT_OPTIONS,
  EXPORT_RESOURCE_OPTIONS,
  useDeleteExportSchedule,
  useUpdateExportSchedule,
} from "@/hooks/queries/useExportSchedules";
import { ScheduledExportForm } from "./ScheduledExportForm";

interface Props {
  sessionId: string;
  schedules: ExportSchedule[];
}

function resourceLabel(value: string): string {
  return EXPORT_RESOURCE_OPTIONS.find((o) => o.value === value)?.label ?? value;
}

function formatLabel(value: string): string {
  return EXPORT_FORMAT_OPTIONS.find((o) => o.value === value)?.label ?? value;
}

function fmtIso(iso: string | null): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

export function ScheduledExportsList({ sessionId, schedules }: Props) {
  const update = useUpdateExportSchedule(sessionId);
  const del = useDeleteExportSchedule(sessionId);
  const [editingId, setEditingId] = useState<string | null>(null);

  if (schedules.length === 0) {
    return (
      <p className="text-[12px] italic text-text-3">
        Aucun export planifié. Créez-en un pour recevoir des exports
        automatiques à intervalles réguliers.
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      {schedules.map((s) => {
        const editing = editingId === s.id;
        return (
          <div
            key={s.id}
            className="rounded-md border border-line bg-bg-2 p-3 text-[12px]"
          >
            <div className="flex flex-wrap items-baseline justify-between gap-3">
              <div className="flex flex-wrap items-baseline gap-2">
                <span className="text-[13px] font-semibold text-text">
                  {resourceLabel(s.resource)}
                </span>
                <span className="rounded bg-bg px-1.5 py-0.5 font-mono text-[11px] text-text-2">
                  {s.cron}
                </span>
                <span className="text-text-3">
                  {formatLabel(s.fmt)} ·{" "}
                  {s.enabled ? (
                    <span className="text-green-400">activé</span>
                  ) : (
                    <span className="text-amber-3">désactivé</span>
                  )}
                </span>
              </div>
              <div className="flex gap-2">
                <Button
                  type="button"
                  variant="subtle"
                  size="sm"
                  onClick={() =>
                    update.mutate({
                      id: s.id,
                      patch: { enabled: !s.enabled },
                    })
                  }
                  disabled={update.isPending}
                >
                  {s.enabled ? "Désactiver" : "Activer"}
                </Button>
                <Button
                  type="button"
                  variant="subtle"
                  size="sm"
                  onClick={() => setEditingId(editing ? null : s.id)}
                >
                  {editing ? "Fermer" : "Éditer"}
                </Button>
                <Button
                  type="button"
                  variant="subtle"
                  size="sm"
                  onClick={() => {
                    if (
                      window.confirm(
                        "Supprimer ce schedule ? Les jobs déjà créés sont conservés.",
                      )
                    ) {
                      del.mutate(s.id);
                    }
                  }}
                  disabled={del.isPending}
                >
                  Supprimer
                </Button>
              </div>
            </div>
            <div className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-[11px] text-text-3 sm:grid-cols-4">
              <div>
                <span className="text-text-4">Prochain : </span>
                {fmtIso(s.next_run_at)}
              </div>
              <div>
                <span className="text-text-4">Dernier : </span>
                {fmtIso(s.last_run_at)}
              </div>
              <div>
                <span className="text-text-4">Last job : </span>
                {s.last_job_id ? (
                  <a
                    href={`/api/v1/jobs/${encodeURIComponent(s.last_job_id)}`}
                    className="font-mono text-blue underline decoration-blue/40 underline-offset-2"
                  >
                    {s.last_job_id.slice(0, 8)}…
                  </a>
                ) : (
                  "—"
                )}
              </div>
              <div>
                <span className="text-text-4">Créé : </span>
                {fmtIso(s.created_at)}
              </div>
            </div>

            {Object.keys(s.params).length > 0 && (
              <details className="mt-2 text-[11px] text-text-3">
                <summary className="cursor-pointer text-text-4">
                  Paramètres ({Object.keys(s.params).length})
                </summary>
                <pre className="mt-1 overflow-x-auto rounded bg-bg p-2 font-mono text-[11px] text-text-2">
                  {JSON.stringify(s.params, null, 2)}
                </pre>
              </details>
            )}

            {editing && (
              <div className="mt-3">
                <ScheduledExportForm
                  mode="edit"
                  initial={s}
                  submitting={update.isPending}
                  error={update.error?.message ?? null}
                  onSubmit={(patch) =>
                    update.mutate(
                      { id: s.id, patch },
                      { onSuccess: () => setEditingId(null) },
                    )
                  }
                  onCancel={() => setEditingId(null)}
                />
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
