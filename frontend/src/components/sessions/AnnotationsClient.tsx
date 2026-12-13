"use client";

/**
 * T-F-45 — UI CRUD annotations (releases, incidents, campagnes, notes).
 */
import { useState } from "react";

import {
  useAnnotations,
  useCreateAnnotation,
  useDeleteAnnotation,
  type AnnotationKind,
} from "@/hooks/queries/useAnnotations";
import { Button } from "@/components/ui";

interface Props {
  sessionId: string;
}

const KIND_BADGE: Record<AnnotationKind, string> = {
  release: "bg-emerald/20 text-emerald border-emerald/40",
  incident: "bg-red/20 text-red border-red/40",
  campaign: "bg-blue/20 text-blue border-blue/40",
  note: "bg-line/70 text-text-3 border-line",
};

export function AnnotationsClient({ sessionId }: Props) {
  const { data, isLoading } = useAnnotations(sessionId);
  const create = useCreateAnnotation(sessionId);
  const del = useDeleteAnnotation(sessionId);

  const [day, setDay] = useState(new Date().toISOString().slice(0, 10));
  const [label, setLabel] = useState("");
  const [kind, setKind] = useState<AnnotationKind>("release");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!label.trim()) {
      setError("Le label est requis.");
      return;
    }
    try {
      await create.mutateAsync({
        day,
        label: label.trim(),
        kind,
        note: note.trim() || undefined,
      });
      setLabel("");
      setNote("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erreur inconnue.");
    }
  }

  if (isLoading) {
    return <p className="text-[12px] italic text-text-3">Chargement…</p>;
  }

  const items = data?.items ?? [];

  return (
    <div className="flex flex-col gap-5">
      <form
        onSubmit={handleSubmit}
        className="flex flex-wrap items-end gap-3 rounded-md border border-line bg-bg-2 p-4"
      >
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Date</span>
          <input
            type="date"
            value={day}
            onChange={(e) => setDay(e.target.value)}
            className="rounded border border-line bg-bg px-2 py-1 text-[12px] text-text"
            required
          />
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Type</span>
          <select
            value={kind}
            onChange={(e) => setKind(e.target.value as AnnotationKind)}
            className="rounded border border-line bg-bg px-2 py-1 text-[12px] text-text"
          >
            <option value="release">release</option>
            <option value="incident">incident</option>
            <option value="campaign">campaign</option>
            <option value="note">note</option>
          </select>
        </label>
        <label className="flex grow flex-col gap-1 text-[11px] text-text-3">
          <span>Label *</span>
          <input
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="ex: Migration HTTPS"
            className="rounded border border-line bg-bg px-2 py-1 text-[12px] text-text"
            required
          />
        </label>
        <label className="flex grow basis-full flex-col gap-1 text-[11px] text-text-3">
          <span>Note (optionnel)</span>
          <textarea
            value={note}
            onChange={(e) => setNote(e.target.value)}
            rows={2}
            className="rounded border border-line bg-bg px-2 py-1 font-mono text-[12px] text-text"
          />
        </label>
        <Button type="submit" disabled={create.isPending}>
          {create.isPending ? "Ajout…" : "Ajouter"}
        </Button>
        {error && (
          <span role="alert" className="text-[11px] text-red">
            {error}
          </span>
        )}
        {data?.unavailable && (
          <span className="text-[11px] italic text-text-4">
            Backend Phase 3 non livré : la création échouera tant que
            l'endpoint <code>/annotations</code> n'est pas disponible.
          </span>
        )}
      </form>

      <div>
        <div className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-text-5">
          Annotations existantes
        </div>
        {items.length === 0 ? (
          <p className="text-[13px] text-text-3">
            Aucune annotation pour cette session.
          </p>
        ) : (
          <ul className="flex flex-col gap-2">
            {items
              .slice()
              .sort((a, b) => b.day.localeCompare(a.day))
              .map((a) => (
                <li
                  key={a.id}
                  className="flex items-center gap-3 rounded-md border border-line bg-bg-2 p-3"
                >
                  <span
                    className={`rounded border px-2 py-0.5 text-[10px] font-bold uppercase ${KIND_BADGE[a.kind]}`}
                  >
                    {a.kind}
                  </span>
                  <span className="font-mono text-[11px] text-text-3">
                    {a.day}
                  </span>
                  <span className="text-[13px] font-semibold text-text">
                    {a.label}
                  </span>
                  {a.note && (
                    <span className="text-[11px] text-text-4">{a.note}</span>
                  )}
                  <button
                    type="button"
                    onClick={() => del.mutate(a.id)}
                    disabled={del.isPending}
                    aria-label={`Supprimer ${a.label}`}
                    className="ml-auto rounded px-2 py-1 text-[11px] text-red hover:bg-red/10"
                  >
                    Supprimer
                  </button>
                </li>
              ))}
          </ul>
        )}
      </div>
    </div>
  );
}
