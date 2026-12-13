"use client";

/**
 * T-F-08 — Error boundary pour /sessions/[id].
 * Distinct de /sessions/error.tsx pour un message contextualisé.
 */

import { useEffect } from "react";
import Link from "next/link";

import { Button } from "@/components/ui";

export default function Error({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("/sessions/[id] error:", error);
  }, [error]);

  const isNotFound = /404|not found/i.test(error.message);

  return (
    <div className="content fade-up" role="alert">
      <div className="mx-auto my-15 max-w-[720px] text-center">
        <div className="mb-3 text-[11px] font-bold uppercase tracking-[0.18em] text-red">
          {isNotFound ? "Session introuvable" : "Erreur"}
        </div>
        <h1 className="m-0 mb-3 text-[28px] font-extrabold tracking-tight text-text">
          {isNotFound
            ? "Cette session n'existe pas (ou a été supprimée)."
            : "Impossible d'afficher cette session."}
        </h1>
        {!isNotFound && (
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
        )}
        <div className="mt-7 flex justify-center gap-3">
          <Button asChild variant="ghost">
            <Link href="/sessions">← Sessions</Link>
          </Button>
          {!isNotFound && (
            <Button onClick={reset} variant="primary">
              Réessayer
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}
