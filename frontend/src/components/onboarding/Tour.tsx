"use client";

/**
 * T-F-58 — Onboarding tour interactif (1ère visite).
 *
 * Pas de dépendance externe : modale séquentielle 8 étapes. Skip persiste
 * en localStorage. Replay depuis Settings.
 */
import { useEffect, useState } from "react";

import { Button } from "@/components/ui";
import {
  TOUR_STEPS,
  dismissOnboarding,
  isOnboardingDismissed,
} from "@/lib/onboarding/steps";

interface Props {
  /** Si fourni, force l'affichage (replay depuis Settings). */
  forceOpen?: boolean;
  /** Si fourni, override la décision auto au mount. */
  initialOpen?: boolean;
  /** Notification de fermeture. */
  onClose?: () => void;
}

export function Tour({ forceOpen, initialOpen, onClose }: Props) {
  const [open, setOpen] = useState(initialOpen ?? false);
  const [step, setStep] = useState(0);

  useEffect(() => {
    if (forceOpen) {
      setOpen(true);
      setStep(0);
      return;
    }
    if (initialOpen !== undefined) return;
    // 1ère visite : ouvre auto si pas dismissed.
    if (!isOnboardingDismissed()) setOpen(true);
  }, [forceOpen, initialOpen]);

  if (!open) return null;
  const current = TOUR_STEPS[step];
  if (!current) return null;
  const isLast = step === TOUR_STEPS.length - 1;
  const isFirst = step === 0;

  const handleClose = () => {
    dismissOnboarding();
    setOpen(false);
    onClose?.();
  };

  return (
    <div
      role="dialog"
      aria-label="Onboarding tour"
      aria-modal="true"
      className="fixed inset-0 z-50 flex items-end justify-end bg-black/40 p-4 sm:items-center sm:justify-center"
    >
      <div className="w-full max-w-md rounded-md border border-line bg-bg-2 p-5 shadow-xl">
        <div className="flex items-center justify-between">
          <span className="text-[10px] uppercase tracking-wider text-text-4">
            Étape {step + 1} / {TOUR_STEPS.length}
          </span>
          <button
            type="button"
            onClick={handleClose}
            aria-label="Fermer le tour"
            className="text-text-3 hover:text-text"
          >
            ✕
          </button>
        </div>
        <h2 className="mt-3 text-[16px] font-bold text-text">
          {current.title}
        </h2>
        <p className="mt-2 text-[13px] leading-relaxed text-text-2">
          {current.body}
        </p>
        {current.hint && (
          <p className="mt-2 font-mono text-[11px] text-blue">
            → {current.hint}
          </p>
        )}
        <div className="mt-5 flex items-center justify-between gap-2">
          <Button
            type="button"
            variant="subtle"
            size="sm"
            onClick={handleClose}
          >
            Skip
          </Button>
          <div className="flex gap-2">
            <Button
              type="button"
              variant="subtle"
              size="sm"
              disabled={isFirst}
              onClick={() => setStep((s) => Math.max(0, s - 1))}
            >
              ← Précédent
            </Button>
            {isLast ? (
              <Button
                type="button"
                variant="primary"
                size="sm"
                onClick={handleClose}
              >
                Terminer
              </Button>
            ) : (
              <Button
                type="button"
                variant="primary"
                size="sm"
                onClick={() => setStep((s) => s + 1)}
              >
                Suivant →
              </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
