"use client";

/**
 * Liste des règles d'alerte — refonte fidèle au design Claude Design.
 * Rangées : nom · règle (mono) · mode · portée · dernier déclenchement ·
 * état · interrupteur. Les actions réelles (acquitter / tester / supprimer)
 * restent accessibles en fin de rangée.
 */
import Link from "next/link";

import { cn } from "@/lib/cn";
import {
  ALERT_KIND_OPTIONS,
  type AlertRule,
  useAlertAck,
  useDeleteAlert,
  useEvaluateAlert,
  useUpdateAlert,
} from "@/hooks/queries/useAlerts";

interface Props {
  rules: AlertRule[];
}

function kindLabel(kind: string): string {
  return ALERT_KIND_OPTIONS.find((o) => o.value === kind)?.label ?? kind;
}

function formatWindow(hours: number): string {
  if (hours % 24 === 0 && hours >= 24) return `${hours / 24} j`;
  return `${hours} h`;
}

function formatDate(iso: string | null): string {
  if (!iso) return "jamais déclenchée";
  try {
    return new Date(iso).toLocaleString("fr-FR", {
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

/** Interrupteur iOS-style (design) branché sur l'activation réelle. */
function Switch({ rule }: { rule: AlertRule }) {
  const update = useUpdateAlert(rule.id);
  return (
    <button
      type="button"
      role="switch"
      aria-checked={rule.enabled}
      aria-label={rule.enabled ? "Mettre en pause" : "Activer"}
      onClick={() => update.mutate({ enabled: !rule.enabled })}
      className={cn(
        "relative h-[22px] w-[40px] shrink-0 rounded-full transition-colors",
        rule.enabled ? "bg-emerald" : "bg-line-2",
      )}
    >
      <span
        aria-hidden
        className={cn(
          "absolute top-[2px] h-[18px] w-[18px] rounded-full bg-white shadow-sm transition-transform",
          rule.enabled ? "translate-x-[20px]" : "translate-x-[2px]",
        )}
      />
    </button>
  );
}

function StateBadge({ rule }: { rule: AlertRule }) {
  const firing = rule.last_state === "firing";
  const acked = firing && Boolean(rule.acked_at);
  const ui = acked
    ? { label: "ACQUITTÉE", cls: "bg-[#FBF1DF] text-amber" }
    : firing
      ? { label: "DÉCLENCHÉE", cls: "bg-[#FDECEA] text-red" }
      : rule.enabled
        ? { label: "ACTIVE", cls: "bg-[#E9F7F0] text-emerald" }
        : { label: "EN PAUSE", cls: "bg-[#EEF2F6] text-text-3" };
  return (
    <span
      className={cn(
        "inline-block whitespace-nowrap rounded-[5px] px-2 py-0.5 text-[10px] font-bold tracking-[0.05em]",
        ui.cls,
      )}
      title={
        acked && rule.acked_by ? `Acquittée par ${rule.acked_by}` : undefined
      }
    >
      {ui.label}
    </span>
  );
}

function Row({ rule }: { rule: AlertRule }) {
  const del = useDeleteAlert();
  const evaluate = useEvaluateAlert();
  const ack = useAlertAck();
  const firing = rule.last_state === "firing";
  const acked = firing && Boolean(rule.acked_at);

  const scope = rule.target_session_id
    ? `session ${rule.target_session_id.slice(0, 8)}…`
    : "toutes les sessions";
  const channel = rule.webhook_url
    ? "webhook"
    : rule.webhook_id
      ? "webhook projet"
      : "aucun canal";

  return (
    <div className="grid grid-cols-[minmax(160px,1fr)_minmax(190px,1.3fr)_96px_150px_150px_92px_44px_auto] items-center gap-3.5 border-t border-[#EEF2F6] px-[18px] py-[13px]">
      <div className="min-w-0">
        <Link
          href={`/alerts/${rule.id}`}
          className="text-[13px] font-semibold text-text no-underline hover:text-blue"
        >
          {rule.name}
        </Link>
      </div>
      <div className="ui-mono text-[11.5px] text-text-3">
        {kindLabel(rule.kind)} ≥ {rule.threshold} · {formatWindow(rule.window_hours)}
      </div>
      <div>
        <span className="inline-block rounded-[6px] border border-line-2 bg-bg-3 px-2 py-1 text-[11px] font-semibold text-text-3">
          Seuil fixe
        </span>
      </div>
      <div className="truncate text-[12px] text-text-3">
        {scope} · {channel}
      </div>
      <div className="text-[12px] text-text-4">
        {formatDate(rule.last_triggered_at)}
      </div>
      <div>
        <StateBadge rule={rule} />
      </div>
      <Switch rule={rule} />
      <div className="flex justify-end gap-2 whitespace-nowrap text-[11px] font-semibold">
        {firing && !acked && (
          <button
            type="button"
            disabled={ack.isPending}
            onClick={() => ack.mutate({ id: rule.id, action: "ack" })}
            className="text-amber hover:underline"
          >
            Acquitter
          </button>
        )}
        {acked && (
          <button
            type="button"
            disabled={ack.isPending}
            onClick={() => ack.mutate({ id: rule.id, action: "unack" })}
            className="text-amber hover:underline"
          >
            Ré-activer
          </button>
        )}
        {firing && (
          <button
            type="button"
            disabled={ack.isPending}
            onClick={() => ack.mutate({ id: rule.id, action: "resolve" })}
            className="text-emerald hover:underline"
          >
            Résoudre
          </button>
        )}
        <button
          type="button"
          disabled={evaluate.isPending}
          onClick={() => evaluate.mutate(rule.id)}
          className="text-text-4 hover:text-text-2"
        >
          {evaluate.isPending && evaluate.variables === rule.id ? "…" : "Tester"}
        </button>
        <button
          type="button"
          onClick={() => {
            if (window.confirm(`Supprimer l'alerte « ${rule.name} » ?`)) {
              del.mutate(rule.id);
            }
          }}
          className="text-text-4 hover:text-red"
        >
          Supprimer
        </button>
      </div>
    </div>
  );
}

export function AlertsList({ rules }: Props) {
  if (rules.length === 0) {
    return (
      <div className="rounded-[10px] border border-line bg-bg-2 px-6 py-10 text-center text-[13px] text-text-3">
        Aucune alerte configurée — créez la première avec « + Nouvelle
        alerte ».
      </div>
    );
  }
  return (
    <div className="overflow-x-auto rounded-[10px] border border-line bg-bg-2">
      <div className="min-w-[980px]">
        {rules.map((r) => (
          <Row key={r.id} rule={r} />
        ))}
      </div>
    </div>
  );
}
