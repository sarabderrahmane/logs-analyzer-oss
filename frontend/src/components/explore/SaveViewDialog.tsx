"use client";

/**
 * T-F-30 — Dialog modal pour sauvegarder une vue.
 *
 * Implémenté en `<div role="dialog">` plutôt que `<dialog>` pour éviter
 * les particularités jsdom (showModal non implémenté). Backdrop en
 * fixed inset, click backdrop → close. Focus initial sur le champ
 * Nom (autoFocus).
 */

import { useEffect, useId, useRef, useState } from "react";

import { Button, Input } from "@/components/ui";

export interface SaveViewDialogProps {
  open: boolean;
  defaultName?: string;
  defaultDescription?: string;
  defaultScope?: "session" | "global";
  isSubmitting?: boolean;
  onClose: () => void;
  onSubmit: (data: {
    name: string;
    description: string;
    scope: "session" | "global";
  }) => void;
}

export function SaveViewDialog({
  open,
  defaultName = "",
  defaultDescription = "",
  defaultScope = "session",
  isSubmitting = false,
  onClose,
  onSubmit,
}: SaveViewDialogProps) {
  const [name, setName] = useState(defaultName);
  const [description, setDescription] = useState(defaultDescription);
  const [scope, setScope] = useState<"session" | "global">(defaultScope);
  const [error, setError] = useState<string | null>(null);
  const titleId = useId();
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (open) {
      setName(defaultName);
      setDescription(defaultDescription);
      setScope(defaultScope);
      setError(null);
    }
  }, [open, defaultName, defaultDescription, defaultScope]);

  // Close on Escape
  useEffect(() => {
    if (!open) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [open, onClose]);

  if (!open) return null;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError("Le nom est requis.");
      return;
    }
    setError(null);
    onSubmit({ name: name.trim(), description: description.trim(), scope });
  };

  return (
    <div
      ref={containerRef}
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
      onClick={(e) => {
        if (e.target === containerRef.current) onClose();
      }}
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
            Sauvegarder cette vue
          </h2>
          <p className="mt-1 text-[12px] text-text-3">
            Conserve les filtres et le tri pour une réutilisation rapide.
          </p>
        </header>

        <label className="flex flex-col gap-1 text-[12px] text-text-2">
          <span>Nom *</span>
          <Input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="ex: PDP Googlebot 5xx"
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
          <label className="flex cursor-pointer items-center gap-2">
            <input
              type="radio"
              name="scope"
              value="session"
              checked={scope === "session"}
              onChange={() => setScope("session")}
            />
            Session uniquement
          </label>
          <label className="flex cursor-pointer items-center gap-2">
            <input
              type="radio"
              name="scope"
              value="global"
              checked={scope === "global"}
              onChange={() => setScope("global")}
            />
            Global (toutes sessions)
          </label>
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
            disabled={isSubmitting}
          >
            Annuler
          </Button>
          <Button type="submit" size="sm" disabled={isSubmitting}>
            {isSubmitting ? "Enregistrement…" : "Enregistrer"}
          </Button>
        </footer>
      </form>
    </div>
  );
}
