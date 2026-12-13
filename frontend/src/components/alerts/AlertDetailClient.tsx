"use client";

/**
 * T-F-50 — Page /alerts/[id] : détail + history + edit.
 */
import { useState } from "react";

import { Button } from "@/components/ui";
import { AlertForm } from "./AlertForm";
import { TriggersHistory } from "./TriggersHistory";
import {
  ALERT_KIND_OPTIONS,
  useAlertDetail,
  useEvaluateAlert,
  useUpdateAlert,
} from "@/hooks/queries/useAlerts";
import { isUnavailable } from "@/lib/queries";

function kindLabel(kind: string): string {
  return ALERT_KIND_OPTIONS.find((o) => o.value === kind)?.label ?? kind;
}

function formatWindow(hours: number): string {
  if (hours % 24 === 0 && hours >= 24) return `${hours / 24} j`;
  return `${hours} h`;
}

interface Props {
  id: string;
}

export function AlertDetailClient({ id }: Props) {
  const { data, isLoading, error } = useAlertDetail(id);
  const update = useUpdateAlert(id);
  const evaluate = useEvaluateAlert();
  const [editing, setEditing] = useState(false);

  if (isLoading) {
    return <p className="text-[12px] italic text-text-3">Chargement…</p>;
  }
  if (error) {
    return (
      <div
        role="alert"
        className="rounded-md border border-red/40 bg-red/10 p-4 text-[13px] text-red"
      >
        Erreur backend : {error.message}
      </div>
    );
  }
  if (!data || isUnavailable(data)) {
    return (
      <div className="rounded-md border border-line bg-bg-2 p-4 text-[13px] text-text-3">
        Endpoint <code>/alerts/{id}</code> indisponible (Phase 4 backend en
        cours).
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-[16px] font-bold text-text">{data.rule.name}</h2>
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="subtle"
            size="sm"
            disabled={evaluate.isPending}
            onClick={() => evaluate.mutate(id)}
          >
            {evaluate.isPending ? "Évaluation…" : "Tester maintenant"}
          </Button>
          <Button
            type="button"
            variant="subtle"
            size="sm"
            onClick={() => setEditing((v) => !v)}
          >
            {editing ? "Fermer" : "Modifier"}
          </Button>
        </div>
      </div>
      {editing ? (
        <AlertForm
          initial={data.rule}
          submitting={update.isPending}
          onSubmit={(body) => {
            update.mutate(body, { onSuccess: () => setEditing(false) });
          }}
          onCancel={() => setEditing(false)}
        />
      ) : (
        <dl className="grid grid-cols-2 gap-3 rounded-md border border-line bg-bg-2 p-4 text-[12px] sm:grid-cols-4">
          <div>
            <dt className="text-[10px] uppercase tracking-wider text-text-4">
              Type
            </dt>
            <dd className="font-mono text-text">{kindLabel(data.rule.kind)}</dd>
          </div>
          <div>
            <dt className="text-[10px] uppercase tracking-wider text-text-4">
              Seuil
            </dt>
            <dd className="font-mono text-text">≥ {data.rule.threshold}</dd>
          </div>
          <div>
            <dt className="text-[10px] uppercase tracking-wider text-text-4">
              Fenêtre
            </dt>
            <dd className="font-mono text-text">
              {formatWindow(data.rule.window_hours)}
            </dd>
          </div>
          <div>
            <dt className="text-[10px] uppercase tracking-wider text-text-4">
              Channel
            </dt>
            <dd className="font-mono text-text">
              {data.rule.webhook_url
                ? "webhook"
                : data.rule.webhook_id
                  ? "project"
                  : "—"}
            </dd>
          </div>
          {data.rule.target_session_id && (
            <div className="col-span-2 sm:col-span-4">
              <dt className="text-[10px] uppercase tracking-wider text-text-4">
                Session cible
              </dt>
              <dd className="font-mono text-[11px] text-text">
                {data.rule.target_session_id}
              </dd>
            </div>
          )}
        </dl>
      )}
      <section className="flex flex-col gap-2">
        <h3 className="text-[13px] font-bold text-text">
          Historique des déclenchements ({data.triggers.length})
        </h3>
        <TriggersHistory triggers={data.triggers} />
      </section>
    </div>
  );
}
