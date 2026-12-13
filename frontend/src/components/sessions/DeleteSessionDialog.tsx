"use client";

/**
 * T-F-22 — Dialog de suppression d'une session avec confirmation
 * "typed-name" (style GitHub : retape le nom pour activer le bouton).
 *
 * Utilise <dialog> natif HTML pour rester sans dépendance Radix
 * supplémentaire et bénéficier du focus trap + Esc to close gratuits.
 */

import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";

import { Button, Input } from "@/components/ui";
import { useDeleteSession } from "@/hooks/mutations/useDeleteSession";

export interface DeleteSessionDialogProps {
  sessionId: string;
  sessionLabel: string;
  /** `true` pour ouvrir le dialog. `false` pour le fermer. */
  open: boolean;
  onClose: () => void;
  /** Where to redirect after success. Default `/sessions`. */
  redirectTo?: string;
}

export function DeleteSessionDialog({
  sessionId,
  sessionLabel,
  open,
  onClose,
  redirectTo = "/sessions",
}: DeleteSessionDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const inputId = useId();
  const router = useRouter();
  const mutation = useDeleteSession();
  const [typed, setTyped] = useState("");
  const matches = typed.trim() === sessionLabel.trim();

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  useEffect(() => {
    if (!open) {
      setTyped("");
      mutation.reset();
    }
  }, [open, mutation]);

  return (
    <dialog
      ref={dialogRef}
      className="rounded-xl border border-line bg-bg-2 p-0 text-text backdrop:bg-black/60"
      onClose={onClose}
      onCancel={onClose}
      aria-labelledby={`${inputId}-title`}
    >
      <div className="flex min-w-[400px] max-w-[480px] flex-col gap-4 p-5">
        <header>
          <h2
            id={`${inputId}-title`}
            className="m-0 text-[15px] font-bold tracking-tight text-text"
          >
            Supprimer cette session ?
          </h2>
          <p className="mt-1 text-[12px] text-text-3">
            Cette action supprime tous les logs et analyses associés. Le
            backend procède à un soft delete (récupération possible 30
            jours).
          </p>
        </header>

        <div className="flex flex-col gap-2">
          <label
            htmlFor={inputId}
            className="text-[11px] font-semibold uppercase tracking-[0.12em] text-text-5"
          >
            Pour confirmer, retapez{" "}
            <span className="font-mono text-text-2">{sessionLabel}</span>
          </label>
          <Input
            id={inputId}
            type="text"
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            placeholder="Nom de la session"
            autoComplete="off"
            autoFocus
          />
        </div>

        {mutation.error && (
          <div
            role="alert"
            className="rounded-md border border-red/40 bg-red/5 p-2 text-[11px] text-red"
          >
            {mutation.error.message}
          </div>
        )}

        <footer className="flex justify-end gap-2">
          <Button variant="ghost" size="sm" onClick={onClose} type="button">
            Annuler
          </Button>
          <Button
            variant="danger"
            size="sm"
            type="button"
            disabled={!matches || mutation.isPending}
            onClick={() =>
              mutation.mutate(sessionId, {
                onSuccess: () => {
                  onClose();
                  router.push(redirectTo);
                },
              })
            }
          >
            {mutation.isPending ? "Suppression…" : "Supprimer définitivement"}
          </Button>
        </footer>
      </div>
    </dialog>
  );
}
