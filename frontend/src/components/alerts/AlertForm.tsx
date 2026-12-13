"use client";

/**
 * Phase F — Form de création / édition d'une règle d'alerte.
 */
import { useState } from "react";

import { Button, Input } from "@/components/ui";
import {
  ALERT_KIND_OPTIONS,
  type AlertKind,
  type AlertRule,
} from "@/hooks/queries/useAlerts";
import { useSegments } from "@/hooks/queries/useSegments";

interface Props {
  initial?: Partial<AlertRule>;
  onSubmit: (rule: Partial<AlertRule>) => void;
  onCancel?: () => void;
  submitting?: boolean;
  error?: string | null;
}

const WINDOWS: { value: number; label: string }[] = [
  { value: 1, label: "1 h" },
  { value: 6, label: "6 h" },
  { value: 24, label: "24 h" },
  { value: 24 * 7, label: "7 j" },
  { value: 24 * 30, label: "30 j" },
];

export function AlertForm({
  initial,
  onSubmit,
  onCancel,
  submitting,
  error,
}: Props) {
  const [name, setName] = useState(initial?.name ?? "");
  const [kind, setKind] = useState<AlertKind>(
    (initial?.kind as AlertKind) ?? ALERT_KIND_OPTIONS[0]!.value,
  );
  const [threshold, setThreshold] = useState(
    initial?.threshold !== undefined ? String(initial.threshold) : "0",
  );
  const [windowHours, setWindowHours] = useState(
    initial?.window_hours ?? 24,
  );
  const [minSampleSize, setMinSampleSize] = useState(
    initial?.min_sample_size ?? 0,
  );
  const [targetSessionId, setTargetSessionId] = useState(
    initial?.target_session_id ?? "",
  );
  const [segmentId, setSegmentId] = useState(initial?.segment_id ?? "");
  // Phase 6.4 étape 3 — segments applicables à la session cible.
  const { data: segments = [] } = useSegments(targetSessionId.trim(), {
    enabled: Boolean(targetSessionId.trim()),
  });
  const [webhookUrl, setWebhookUrl] = useState(initial?.webhook_url ?? "");
  const [cooldown, setCooldown] = useState(initial?.cooldown_minutes ?? 60);
  const [enabled, setEnabled] = useState(initial?.enabled ?? true);
  const [validationError, setValidationError] = useState<string | null>(null);

  const onSave = () => {
    if (!name.trim()) {
      setValidationError("Le nom est requis.");
      return;
    }
    const t = Number(threshold);
    if (!Number.isFinite(t)) {
      setValidationError("Threshold doit être numérique.");
      return;
    }
    setValidationError(null);
    onSubmit({
      name: name.trim(),
      kind,
      threshold: t,
      window_hours: windowHours,
      min_sample_size: minSampleSize,
      target_session_id: targetSessionId.trim() || null,
      segment_id: segmentId.trim() || null,
      webhook_url: webhookUrl.trim() || null,
      cooldown_minutes: cooldown,
      enabled,
    });
  };

  const kindHint =
    ALERT_KIND_OPTIONS.find((o) => o.value === kind)?.description ?? "";

  return (
    <div className="flex flex-col gap-3 rounded-md border border-line bg-bg-2 p-4">
      <label className="flex flex-col gap-1 text-[11px] text-text-3">
        <span>Nom</span>
        <Input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="ex: Drop Googlebot 24h"
        />
      </label>

      <label className="flex flex-col gap-1 text-[11px] text-text-3">
        <span>Type de règle</span>
        <select
          value={kind}
          onChange={(e) => setKind(e.target.value as AlertKind)}
          className="rounded border border-line bg-bg-2 px-2 py-1.5 text-[12px] text-text"
        >
          {ALERT_KIND_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        <span className="text-[11px] text-text-4">{kindHint}</span>
      </label>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>
            {kind === "googlebot_crawl_anomaly"
              ? "Seuil (écarts-types)"
              : "Seuil"}
          </span>
          <Input
            type="number"
            step="any"
            value={threshold}
            onChange={(e) => setThreshold(e.target.value)}
            placeholder={kind === "googlebot_crawl_anomaly" ? "ex: 2" : "ex: 5"}
          />
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Fenêtre</span>
          <select
            value={windowHours}
            onChange={(e) => setWindowHours(Number(e.target.value))}
            className="rounded border border-line bg-bg-2 px-2 py-1.5 text-[12px] text-text"
          >
            {WINDOWS.map((w) => (
              <option key={w.value} value={w.value}>
                {w.label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Sample min</span>
          <Input
            type="number"
            min="0"
            value={String(minSampleSize)}
            onChange={(e) => setMinSampleSize(Number(e.target.value) || 0)}
          />
        </label>
      </div>

      <label className="flex flex-col gap-1 text-[11px] text-text-3">
        <span>Session cible (UUID)</span>
        <Input
          value={targetSessionId}
          onChange={(e) => setTargetSessionId(e.target.value)}
          placeholder="UUID de la session à surveiller"
          monospaced
        />
      </label>

      {segments.length > 0 && (
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Périmètre (segment) — optionnel</span>
          <select
            value={segmentId}
            onChange={(e) => setSegmentId(e.target.value)}
            aria-label="Segment de périmètre"
            className="rounded border border-line bg-bg-2 px-2 py-1.5 text-[12px] text-text"
          >
            <option value="">Toute la session</option>
            {segments.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name} ({s.scope})
              </option>
            ))}
          </select>
          <span className="text-[11px] text-text-4">
            Restreint la règle aux URLs du segment (ex : « 5xx sur /produit »).
          </span>
        </label>
      )}

      <label className="flex flex-col gap-1 text-[11px] text-text-3">
        <span>Webhook URL (Slack, Teams, generic) — optionnel</span>
        <Input
          value={webhookUrl}
          onChange={(e) => setWebhookUrl(e.target.value)}
          placeholder="https://hooks.slack.com/..."
        />
      </label>

      <label className="flex flex-col gap-1 text-[11px] text-text-3 sm:max-w-[200px]">
        <span>Cooldown (minutes)</span>
        <Input
          type="number"
          min="0"
          value={String(cooldown)}
          onChange={(e) => setCooldown(Number(e.target.value) || 0)}
        />
      </label>

      <label className="flex items-center gap-2 text-[12px] text-text-2">
        <input
          type="checkbox"
          checked={enabled}
          onChange={(e) => setEnabled(e.target.checked)}
          className="h-3.5 w-3.5"
        />
        Activer immédiatement
      </label>

      {(validationError || error) && (
        <div
          role="alert"
          className="rounded border border-red/40 bg-red/10 px-3 py-2 text-[12px] text-red"
        >
          {validationError ?? error}
        </div>
      )}

      <div className="flex gap-2">
        <Button
          type="button"
          variant="primary"
          size="sm"
          onClick={onSave}
          disabled={submitting}
        >
          {submitting ? "Enregistrement…" : "Enregistrer"}
        </Button>
        {onCancel && (
          <Button
            type="button"
            variant="subtle"
            size="sm"
            onClick={onCancel}
            disabled={submitting}
          >
            Annuler
          </Button>
        )}
      </div>
    </div>
  );
}
