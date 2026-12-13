"use client";

/**
 * T-F-51 — Form création d'une intégration.
 *
 * Chaque type a son propre set de champs ; les secrets sont en password
 * et ne sont jamais réaffichés (le backend renvoie un masque).
 */
import { useState } from "react";

import { Button, Input } from "@/components/ui";
import {
  type IntegrationType,
  useCreateIntegration,
} from "@/hooks/queries/useIntegrations";

interface Props {
  onCreated?: () => void;
}

const TYPES: { key: IntegrationType; label: string }[] = [
  { key: "slack", label: "Slack" },
  { key: "email", label: "Email" },
  { key: "webhook", label: "Webhook" },
];

export function NewIntegrationForm({ onCreated }: Props) {
  const [type, setType] = useState<IntegrationType>("slack");
  const [label, setLabel] = useState("");
  const [config, setConfig] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const create = useCreateIntegration();

  const setField = (k: string, v: string) =>
    setConfig((prev) => ({ ...prev, [k]: v }));

  const fields =
    type === "slack"
      ? [
          { k: "webhook_url", label: "Webhook URL", type: "password" },
          { k: "channel", label: "Channel (#…)", type: "text" },
        ]
      : type === "email"
        ? [
            { k: "to", label: "Destinataire", type: "email" },
            { k: "frequency", label: "Fréquence (immediate/daily)", type: "text" },
          ]
        : [
            { k: "url", label: "URL", type: "url" },
            { k: "headers", label: "Headers JSON (optionnel)", type: "text" },
            { k: "secret", label: "Signing secret", type: "password" },
          ];

  const onSave = () => {
    if (!label.trim()) {
      setError("Le label est requis.");
      return;
    }
    for (const f of fields) {
      if (f.k !== "headers" && !(config[f.k] ?? "").trim()) {
        setError(`Le champ « ${f.label} » est requis.`);
        return;
      }
    }
    setError(null);
    create.mutate(
      { type, label: label.trim(), config },
      {
        onSuccess: () => {
          setLabel("");
          setConfig({});
          onCreated?.();
        },
      },
    );
  };

  return (
    <div className="flex flex-col gap-3 rounded-md border border-line bg-bg-2 p-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Type</span>
          <select
            value={type}
            onChange={(e) => {
              setType(e.target.value as IntegrationType);
              setConfig({});
            }}
            className="rounded border border-line bg-bg-2 px-2 py-1.5 text-[12px] text-text"
          >
            {TYPES.map((t) => (
              <option key={t.key} value={t.key}>
                {t.label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Label</span>
          <Input
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="ex: SEO alerts #seo-alerts"
          />
        </label>
      </div>
      <div className="flex flex-col gap-2">
        {fields.map((f) => (
          <label
            key={f.k}
            className="flex flex-col gap-1 text-[11px] text-text-3"
          >
            <span>{f.label}</span>
            <Input
              type={f.type}
              value={config[f.k] ?? ""}
              onChange={(e) => setField(f.k, e.target.value)}
            />
          </label>
        ))}
      </div>
      {error && (
        <div
          role="alert"
          className="rounded border border-red/40 bg-red/10 px-3 py-2 text-[12px] text-red"
        >
          {error}
        </div>
      )}
      <div>
        <Button
          type="button"
          variant="primary"
          size="sm"
          disabled={create.isPending}
          onClick={onSave}
        >
          {create.isPending ? "Création…" : "Ajouter"}
        </Button>
      </div>
    </div>
  );
}
