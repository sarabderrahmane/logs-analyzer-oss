"use client";

/**
 * Phase 6.1 (Data Explorer) — « Enregistrer comme segment ».
 *
 * Relie l'établi visuel (QueryState) à l'infrastructure des segments
 * nommés : projette l'état courant sur ses clés de périmètre
 * (`queryStateToSegmentScope`) et le persiste via `useCreateSegment`.
 * La portée « projet » est le cœur de l'écart Oncrawl/Botify : définir
 * un périmètre une fois, l'appliquer à toutes les sessions du projet.
 *
 * Dialog en `<div role="dialog">` (mêmes contraintes jsdom que
 * SaveViewDialog) ; le bouton est désactivé tant qu'aucun filtre de
 * périmètre n'est exprimé (un segment vide serait rejeté en 422).
 */

import { useEffect, useId, useState } from "react";

import { Button, Input } from "@/components/ui";
import { useCreateSegment, type SegmentScope } from "@/hooks/queries/useSegments";
import { queryStateToSegmentScope, segmentParamSummary } from "@/lib/segments";
import type { QueryState } from "@/lib/queryBuilder/types";

export interface SaveSegmentButtonProps {
  sessionId: string;
  state: QueryState;
}

const SCOPE_OPTIONS: { value: SegmentScope; label: string; hint: string }[] = [
  { value: "session", label: "Session uniquement", hint: "visible sur cette session" },
  {
    value: "project",
    label: "Projet",
    hint: "réutilisable sur toutes les sessions du projet",
  },
  { value: "global", label: "Global", hint: "visible sur toutes les sessions" },
];

export function SaveSegmentButton({ sessionId, state }: SaveSegmentButtonProps) {
  const [open, setOpen] = useState(false);
  const scopeParams = queryStateToSegmentScope(state);
  const empty = Object.keys(scopeParams).length === 0;

  return (
    <>
      <Button
        type="button"
        variant="ghost"
        size="sm"
        disabled={empty}
        title={
          empty
            ? "Ajoutez au moins un filtre de périmètre pour enregistrer un segment"
            : undefined
        }
        onClick={() => setOpen(true)}
      >
        Enregistrer comme segment
      </Button>
      <SaveSegmentDialog
        open={open}
        sessionId={sessionId}
        scopeParams={scopeParams}
        onClose={() => setOpen(false)}
      />
    </>
  );
}

function SaveSegmentDialog({
  open,
  sessionId,
  scopeParams,
  onClose,
}: {
  open: boolean;
  sessionId: string;
  scopeParams: ReturnType<typeof queryStateToSegmentScope>;
  onClose: () => void;
}) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [scope, setScope] = useState<SegmentScope>("session");
  const [error, setError] = useState<string | null>(null);
  const titleId = useId();
  const create = useCreateSegment(sessionId);

  useEffect(() => {
    if (open) {
      setName("");
      setDescription("");
      setScope("session");
      setError(null);
    }
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [open, onClose]);

  if (!open) return null;

  const summary = segmentParamSummary(scopeParams);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError("Le nom est requis.");
      return;
    }
    setError(null);
    create.mutate(
      {
        name: name.trim(),
        scope,
        params: scopeParams,
        description: description.trim() || undefined,
      },
      {
        onSuccess: () => onClose(),
        onError: (err) =>
          setError(
            err instanceof Error ? err.message : "Échec de l'enregistrement.",
          ),
      },
    );
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
    >
      <form
        onSubmit={handleSubmit}
        className="flex w-[480px] max-w-[92vw] flex-col gap-4 rounded-xl border border-line bg-bg-2 p-5"
      >
        <header>
          <h2
            id={titleId}
            className="m-0 text-[16px] font-bold tracking-tight text-text"
          >
            Enregistrer comme segment
          </h2>
          <p className="mt-1 text-[12px] text-text-3">
            Persiste le périmètre courant pour le réutiliser comme segment nommé.
          </p>
        </header>

        <div className="rounded-md border border-line bg-bg px-3 py-2 text-[12px] text-text-2">
          <span className="text-[10px] uppercase tracking-[0.12em] text-text-5">
            Périmètre
          </span>
          <div className="mt-1 font-mono text-text">{summary || "—"}</div>
        </div>

        <label className="flex flex-col gap-1 text-[12px] text-text-2">
          <span>Nom *</span>
          <Input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="ex: Pages produit indexables"
            autoFocus
            required
          />
        </label>

        <label className="flex flex-col gap-1 text-[12px] text-text-2">
          <span>Description</span>
          <textarea
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            rows={2}
            className="rounded-md border border-line bg-bg-3 px-3 py-2 text-[12px] text-text outline-none focus:border-cyan"
            placeholder="(optionnel)"
          />
        </label>

        <fieldset className="flex flex-col gap-2 text-[12px] text-text-2">
          <legend className="text-[10px] uppercase tracking-[0.12em] text-text-5">
            Portée
          </legend>
          {SCOPE_OPTIONS.map((opt) => (
            <label
              key={opt.value}
              className="flex cursor-pointer items-center gap-2"
            >
              <input
                type="radio"
                name="segment-scope"
                value={opt.value}
                checked={scope === opt.value}
                onChange={() => setScope(opt.value)}
              />
              <span>
                {opt.label}
                <span className="ml-1 text-text-4">— {opt.hint}</span>
              </span>
            </label>
          ))}
        </fieldset>

        {error && (
          <p role="alert" className="text-[12px] text-red">
            {error}
          </p>
        )}

        <footer className="flex items-center justify-end gap-2">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={onClose}
            disabled={create.isPending}
          >
            Annuler
          </Button>
          <Button type="submit" size="sm" disabled={create.isPending}>
            {create.isPending ? "Enregistrement…" : "Enregistrer"}
          </Button>
        </footer>
      </form>
    </div>
  );
}
