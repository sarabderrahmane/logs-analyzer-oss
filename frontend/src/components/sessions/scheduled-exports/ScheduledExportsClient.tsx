"use client";

/**
 * Panneau /sessions/{id}/scheduled-exports — CRUD des exports planifiés.
 *
 * Backend : api/export_schedules.py (T-B-P4).
 */
import { useState } from "react";

import { Button } from "@/components/ui";
import {
  isExportSchedulesUnavailable,
  useCreateExportSchedule,
  useExportSchedules,
} from "@/hooks/queries/useExportSchedules";
import { ScheduledExportForm } from "./ScheduledExportForm";
import { ScheduledExportsList } from "./ScheduledExportsList";

interface Props {
  sessionId: string;
}

export function ScheduledExportsClient({ sessionId }: Props) {
  const { data, isLoading, error } = useExportSchedules(sessionId);
  const create = useCreateExportSchedule(sessionId);
  const [showForm, setShowForm] = useState(false);

  if (isLoading) {
    return <p className="text-[12px] italic text-text-3">Chargement…</p>;
  }
  if (error) {
    return (
      <div className="rounded-md border border-red/40 bg-red/10 p-4 text-[13px] text-red">
        Erreur backend : {error.message}
      </div>
    );
  }
  if (!data || isExportSchedulesUnavailable(data)) {
    const reason = data && isExportSchedulesUnavailable(data) ? data.reason : "network";
    return (
      <div className="rounded-md border border-amber-2/40 bg-amber-2/5 p-4 text-[13px] text-text-3">
        L'API <code>/sessions/{sessionId}/export-schedules</code> n'est pas
        disponible (
        {reason === "not_found"
          ? "endpoint absent — migration meta probablement non appliquée"
          : "backend hors-ligne ou injoignable"}
        ).
      </div>
    );
  }

  const items = data;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <p className="text-[12px] text-text-3">
          {items.length} export(s) planifié(s) · le scheduler tick toutes les
          5 minutes.
        </p>
        <Button
          type="button"
          variant="primary"
          size="sm"
          onClick={() => setShowForm((v) => !v)}
        >
          {showForm ? "Fermer" : "Nouvel export planifié"}
        </Button>
      </div>
      {showForm && (
        <ScheduledExportForm
          mode="create"
          submitting={create.isPending}
          error={create.error?.message ?? null}
          onSubmit={(payload) => {
            create.mutate(
              payload as Parameters<typeof create.mutate>[0],
              { onSuccess: () => setShowForm(false) },
            );
          }}
          onCancel={() => setShowForm(false)}
        />
      )}
      <ScheduledExportsList sessionId={sessionId} schedules={items} />
    </div>
  );
}
