"use client";

/**
 * T-F-06 / T-F-12 — PendingShell client component.
 *
 * Affiché quand une session est en `created`, `processing` ou `failed`.
 * Polle GET /api/sessions/{id} via TanStack Query (`useSessionStatus`).
 * Dès que le statut bascule en `processed`, on `router.refresh()` la page
 * Next pour afficher la vue analytics complète.
 */

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";

import { cn } from "@/lib/cn";
import { type Session } from "@/lib/api";
import { useSessionStatus } from "@/hooks/useSessionStatus";

interface Props {
  initialSession: Session;
  statusLabel: string;
}

const STATUS_TONE: Record<string, string> = {
  failed: "bg-red",
  processing: "bg-cyan",
  created: "bg-text-4",
  processed: "bg-emerald-3",
};

export function PendingShell({
  initialSession,
  statusLabel: initialLabel,
}: Props) {
  const router = useRouter();
  const { data: session = initialSession } = useSessionStatus(
    initialSession.id,
    { initialData: initialSession },
  );

  useEffect(() => {
    if (session.status === "processed") {
      // Re-fetch toute la page (analytics) côté serveur.
      router.refresh();
    }
  }, [session.status, router]);

  const { label, site_url: siteUrl, file_name: fileName, error } = session;
  const rawStatus = session.status;
  const dotClass = STATUS_TONE[rawStatus] ?? "bg-text-4";
  const statusLabel = rawStatus === initialSession.status ? initialLabel : rawStatus;

  return (
    <div className="content fade-up">
      <div className="mx-auto max-w-[880px]">
        <Link href="/sessions" className="back-link">
          ← Sessions
        </Link>
        <div className="mb-7">
          <div className="mb-2 text-[10px] font-bold uppercase tracking-[0.18em] text-text-5">
            Session · {statusLabel}
          </div>
          <h1 className="m-0 mb-2 text-[32px] font-bold tracking-tight text-text">
            {label}
          </h1>
          <div className="ui-mono text-[13px] text-text-3">{siteUrl}</div>
        </div>

        <section
          className="fade-up mb-4 rounded-xl border border-line bg-bg-2 p-7"
          role="status"
          aria-live="polite"
          aria-label={`Session ${statusLabel}`}
        >
          <div className="mb-4 flex items-center gap-3">
            <span
              aria-hidden
              className={cn(
                "h-[9px] w-[9px] rounded-full",
                dotClass,
                rawStatus === "processing" &&
                  "live-dot motion-reduce:animate-none",
              )}
            />
            <span className="text-[13px] font-bold uppercase tracking-[0.1em] text-text-2">
              {rawStatus}
            </span>
          </div>
          <p className="m-0 text-[14px] text-text-2">
            {rawStatus === "created"
              ? "La session est créée mais aucun fichier n'a encore été uploadé."
              : rawStatus === "processing"
                ? "Le fichier est en cours d'ingestion — DuckDB construit les indices. Cette page se rafraîchira automatiquement."
                : rawStatus === "failed"
                  ? "L'ingestion a échoué. Voir les logs backend pour le détail."
                  : "Statut inconnu."}
          </p>
          {fileName && (
            <p className="ui-mono mt-2.5 text-[12px] text-text-4">
              fichier : {fileName}
            </p>
          )}
          {error && (
            <div
              role="alert"
              className="mt-4 rounded-r-md border-l-2 border-red bg-red/20 px-4 py-3"
            >
              <div className="mb-1 text-[10px] font-bold uppercase tracking-[0.14em] text-red">
                Erreur
              </div>
              <p className="ui-mono m-0 text-[13px] text-red/90">{error}</p>
            </div>
          )}
        </section>
        <p className="ui-mono m-0 text-[11px] text-text-5">
          session id · {session.id}
        </p>
      </div>
    </div>
  );
}
