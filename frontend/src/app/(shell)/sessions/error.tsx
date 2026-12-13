"use client";

/**
 * T-F-08 — Error boundary pour /sessions.
 * Capté par Next.js si la page crash côté SSR.
 */

import { useEffect } from "react";

import { Button } from "@/components/ui";

export default function Error({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("/sessions error:", error);
  }, [error]);

  return (
    <div className="content fade-up" role="alert">
      <div className="mx-auto my-15 max-w-[720px] text-center">
        <div className="mb-3 text-[11px] font-bold uppercase tracking-[0.18em] text-red">
          Erreur
        </div>
        <h1 className="m-0 mb-3 text-[28px] font-extrabold tracking-tight text-text">
          Impossible de charger les sessions.
        </h1>
        <p className="ui-mono m-0 mb-7 break-words text-[13px] text-text-3">
          {error.message}
          {error.digest && (
            <>
              <br />
              <span className="text-[11px] text-text-5">
                digest: {error.digest}
              </span>
            </>
          )}
        </p>
        <Button onClick={reset} variant="primary">
          Réessayer
        </Button>
      </div>
    </div>
  );
}
