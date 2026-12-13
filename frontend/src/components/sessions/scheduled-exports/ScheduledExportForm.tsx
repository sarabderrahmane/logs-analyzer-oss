"use client";

/**
 * Form de création / édition d'un export planifié.
 *
 * Les params backend sont strictement whitelistés côté serveur
 * (cf services/export_scheduler.py:validate_params). Ce form expose
 * seulement les champs métier (bot_family, status, sort, limit) et
 * laisse le backend rejeter en 422 si les bornes sont dépassées.
 */
import { useState } from "react";

import { Button, Input, Select } from "@/components/ui";
import {
  CRON_PRESETS,
  EXPORT_FORMAT_OPTIONS,
  EXPORT_RESOURCE_OPTIONS,
  type ExportFormat,
  type ExportResource,
  type ExportSchedule,
  type ExportScheduleCreate,
  type ExportSchedulePatch,
} from "@/hooks/queries/useExportSchedules";

type Mode = "create" | "edit";

interface Props {
  mode: Mode;
  initial?: ExportSchedule;
  onSubmit: (payload: ExportScheduleCreate | ExportSchedulePatch) => void;
  onCancel?: () => void;
  submitting?: boolean;
  error?: string | null;
}

export function ScheduledExportForm({
  mode,
  initial,
  onSubmit,
  onCancel,
  submitting,
  error,
}: Props) {
  const [cron, setCron] = useState(initial?.cron ?? CRON_PRESETS[0]!.value);
  const [resource, setResource] = useState<ExportResource>(
    initial?.resource ?? "top-urls",
  );
  const [fmt, setFmt] = useState<ExportFormat>(initial?.fmt ?? "csv");
  const [botFamily, setBotFamily] = useState(
    String(initial?.params.bot_family ?? "googlebot"),
  );
  const [limit, setLimit] = useState(
    initial?.params.limit !== undefined ? String(initial.params.limit) : "",
  );
  const [statusMin, setStatusMin] = useState(
    initial?.params.status_min !== undefined
      ? String(initial.params.status_min)
      : "",
  );
  const [statusMax, setStatusMax] = useState(
    initial?.params.status_max !== undefined
      ? String(initial.params.status_max)
      : "",
  );
  const [urlGlob, setUrlGlob] = useState(
    String(initial?.params.url_glob ?? ""),
  );
  const [enabled, setEnabled] = useState(initial?.enabled ?? true);
  const [validationError, setValidationError] = useState<string | null>(null);

  const onSave = () => {
    if (!cron.trim()) {
      setValidationError("Le cron est requis.");
      return;
    }
    const params: Record<string, unknown> = {};
    if (botFamily.trim()) params.bot_family = botFamily.trim();
    if (limit.trim()) {
      const n = Number(limit);
      if (!Number.isFinite(n) || n < 1 || n > 1_000_000) {
        setValidationError("limit doit être dans [1, 1 000 000].");
        return;
      }
      params.limit = n;
    }
    if (statusMin.trim()) {
      const n = Number(statusMin);
      if (!Number.isInteger(n) || n < 100 || n > 599) {
        setValidationError("status_min doit être un entier dans [100, 599].");
        return;
      }
      params.status_min = n;
    }
    if (statusMax.trim()) {
      const n = Number(statusMax);
      if (!Number.isInteger(n) || n < 100 || n > 599) {
        setValidationError("status_max doit être un entier dans [100, 599].");
        return;
      }
      params.status_max = n;
    }
    if (urlGlob.trim()) params.url_glob = urlGlob.trim();
    setValidationError(null);

    if (mode === "create") {
      onSubmit({
        cron: cron.trim(),
        resource,
        fmt,
        params,
        enabled,
      } satisfies ExportScheduleCreate);
    } else {
      onSubmit({
        cron: cron.trim(),
        params,
        enabled,
      } satisfies ExportSchedulePatch);
    }
  };

  return (
    <div className="flex flex-col gap-3 rounded-md border border-line bg-bg-2 p-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Cron</span>
          <Select
            value={
              CRON_PRESETS.some((p) => p.value === cron) ? cron : "__custom__"
            }
            onChange={(e) => {
              const v = e.target.value;
              if (v !== "__custom__") setCron(v);
            }}
          >
            {CRON_PRESETS.map((p) => (
              <option key={p.value} value={p.value}>
                {p.label} ({p.value})
              </option>
            ))}
            <option value="__custom__">Personnalisé…</option>
          </Select>
          <Input
            value={cron}
            onChange={(e) => setCron(e.target.value)}
            placeholder="0 6 * * *"
            monospaced
          />
        </label>

        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Ressource</span>
          <Select
            value={resource}
            onChange={(e) => setResource(e.target.value as ExportResource)}
            disabled={mode === "edit"}
          >
            {EXPORT_RESOURCE_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </Select>
          <span className="text-[11px] text-text-4">
            {EXPORT_RESOURCE_OPTIONS.find((o) => o.value === resource)
              ?.description ?? ""}
          </span>
        </label>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Format</span>
          <Select
            value={fmt}
            onChange={(e) => setFmt(e.target.value as ExportFormat)}
            disabled={mode === "edit"}
          >
            {EXPORT_FORMAT_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </Select>
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Bot family</span>
          <Input
            value={botFamily}
            onChange={(e) => setBotFamily(e.target.value)}
            placeholder="googlebot"
          />
        </label>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Limit (optionnel)</span>
          <Input
            type="number"
            min={1}
            max={1_000_000}
            value={limit}
            onChange={(e) => setLimit(e.target.value)}
            placeholder="ex: 10000"
          />
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Status min</span>
          <Input
            type="number"
            min={100}
            max={599}
            value={statusMin}
            onChange={(e) => setStatusMin(e.target.value)}
            placeholder="100"
          />
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Status max</span>
          <Input
            type="number"
            min={100}
            max={599}
            value={statusMax}
            onChange={(e) => setStatusMax(e.target.value)}
            placeholder="599"
          />
        </label>
      </div>

      <label className="flex flex-col gap-1 text-[11px] text-text-3">
        <span>URL glob (optionnel, pattern SQL LIKE)</span>
        <Input
          value={urlGlob}
          onChange={(e) => setUrlGlob(e.target.value)}
          placeholder="/blog/%"
          monospaced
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
          {submitting
            ? "Enregistrement…"
            : mode === "create"
              ? "Créer"
              : "Mettre à jour"}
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
