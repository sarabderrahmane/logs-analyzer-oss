"use client";

/**
 * T-F-33 / Phase 5.7 — ShareViewButton.
 *
 * Crée un lien court côté serveur (`POST /sessions/{id}/shared-views`,
 * ID court + expiration 90 j) et copie `…/explore#s=<id>` dans le
 * presse-papier. Si le POST échoue (offline, session non prête), retombe
 * sur l'ancien hash lz-string `#q=<lz>` — plus long mais autonome.
 */

import { useState } from "react";

import { Button } from "@/components/ui";
import { encodeShareHash, encodeStateToHash } from "@/lib/urlState";
import type { QueryState } from "@/lib/queryBuilder/types";

export interface ShareViewButtonProps {
  sessionId: string;
  state: QueryState;
}

async function createShortLink(
  sessionId: string,
  state: QueryState,
): Promise<string | null> {
  try {
    const res = await fetch(`/api/v1/sessions/${sessionId}/shared-views`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ state }),
    });
    if (!res.ok) return null;
    const body = (await res.json()) as { id?: string };
    return body.id ?? null;
  } catch {
    return null;
  }
}

export function ShareViewButton({ sessionId, state }: ShareViewButtonProps) {
  const [feedback, setFeedback] = useState<
    { kind: "success" | "error"; message: string } | null
  >(null);
  const [busy, setBusy] = useState(false);

  const handleClick = async () => {
    setBusy(true);
    try {
      const base =
        typeof window !== "undefined"
          ? `${window.location.origin}${window.location.pathname}`
          : "";

      const shareId = await createShortLink(sessionId, state);
      let hash: string;
      let message: string;
      if (shareId) {
        hash = encodeShareHash(shareId);
        message = "Lien court copié (valable 90 jours).";
      } else {
        // Fallback autonome : l'état complet dans le hash (lien long).
        hash = encodeStateToHash(state);
        message = "Lien copié (long — serveur injoignable).";
      }
      if (!hash) {
        setFeedback({ kind: "error", message: "Impossible d'encoder l'état." });
        return;
      }
      const fullUrl = `${base}${hash}`;

      if (typeof navigator !== "undefined" && navigator.clipboard) {
        await navigator.clipboard.writeText(fullUrl);
        setFeedback({ kind: "success", message });
      } else {
        setFeedback({ kind: "error", message: "Clipboard indisponible." });
      }
    } catch (e) {
      setFeedback({
        kind: "error",
        message:
          e instanceof Error && e.message ? e.message : "Échec de la copie.",
      });
    } finally {
      setBusy(false);
      setTimeout(() => setFeedback(null), 3000);
    }
  };

  return (
    <div className="inline-flex items-center gap-2">
      <Button
        type="button"
        variant="ghost"
        size="sm"
        onClick={handleClick}
        disabled={busy}
        aria-label="Partager cette vue (copier le lien)"
      >
        Partager
      </Button>
      {feedback && (
        <span
          role="status"
          aria-live="polite"
          className={`text-[11px] ${
            feedback.kind === "success" ? "text-emerald" : "text-red"
          }`}
        >
          {feedback.message}
        </span>
      )}
    </div>
  );
}
