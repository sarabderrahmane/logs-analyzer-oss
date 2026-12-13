"use client";

/**
 * Phase 1 — Encart de statut du crawl CrawlObserver auto-declenche au
 * 1er upload de la session. Affiche le state local + un lien direct
 * vers le crawl distant + un bouton "(Re)lancer" si echec / non config.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button, ErrorState, SectionCard } from "@/components/ui";
import { triggerAutoCrawl, type Session } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";

interface Props {
  session: Session;
  /**
   * URL externe a laquelle pointer pour ouvrir le dashboard du crawl
   * distant. Si non fournie, on n'affiche pas de lien sortant.
   */
  remoteUiBase?: string;
}

const STATUS_LABEL: Record<string, string> = {
  triggered: "Crawl declenche",
  failed: "Echec du declenchement",
  not_configured: "CrawlObserver non configure",
  imported: "Import termine",
};

const STATUS_TONE: Record<string, string> = {
  triggered: "border-cyan/40 bg-cyan/5 text-cyan",
  failed: "border-red-2/40 bg-red/5 text-red",
  not_configured: "border-line bg-bg/40 text-text-3",
  imported: "border-emerald/40 bg-emerald/5 text-emerald",
};

export function AutoCrawlStatus({ session, remoteUiBase }: Props) {
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const trigger = useMutation({
    mutationFn: () => triggerAutoCrawl(session.id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.sessions.detail(session.id) });
    },
    onError: (e) => setError(e instanceof Error ? e.message : String(e)),
  });

  const status = session.crawlobserver_status ?? null;
  const remoteId = session.crawlobserver_session_id ?? null;
  const tone = status ? STATUS_TONE[status] ?? "border-line" : "border-line";
  const label = status ? STATUS_LABEL[status] ?? status : "Pas encore declenche";

  return (
    <SectionCard
      eyebrow="Phase 1 · auto"
      title="Crawl CrawlObserver lie a la session"
      description={
        "Au 1er upload de logs, on declenche automatiquement un crawl du " +
        "site sur l'instance CrawlObserver. Le resultat est ensuite " +
        "importable depuis le panneau ci-dessous."
      }
    >
      <div className="flex flex-col gap-3">
        <div
          className={`flex items-center justify-between gap-3 rounded-md border px-3 py-2 text-[12px] ${tone}`}
        >
          <span className="font-mono">{label}</span>
          {remoteId && (
            <span className="font-mono text-[11px] text-text-4">
              remote_id={remoteId.slice(0, 8)}…
            </span>
          )}
        </div>

        {remoteId && remoteUiBase && (
          <a
            href={`${remoteUiBase.replace(/\/$/, "")}/sessions/${remoteId}`}
            target="_blank"
            rel="noreferrer"
            className="text-[12px] text-blue underline"
          >
            Ouvrir dans CrawlObserver →
          </a>
        )}

        <div className="flex gap-2">
          <Button
            variant="subtle"
            size="sm"
            onClick={() => trigger.mutate()}
            disabled={trigger.isPending}
          >
            {trigger.isPending
              ? "Declenchement…"
              : status === "triggered"
                ? "Relancer un crawl"
                : status === "failed" || status === "not_configured"
                  ? "Reessayer"
                  : "Lancer un crawl maintenant"}
          </Button>
          {remoteId && (
            <Button
              variant="subtle"
              size="sm"
              onClick={() =>
                navigator.clipboard?.writeText(remoteId).catch(() => {})
              }
              title="Copier l'ID du crawl distant"
            >
              copier id
            </Button>
          )}
        </div>

        {error && <ErrorState title="Echec du trigger" details={error} />}

        {trigger.data && trigger.data.triggered && (
          <p className="m-0 text-[11px] text-emerald">
            Crawl lance · remote_id={trigger.data.remote_session_id}
          </p>
        )}
      </div>
    </SectionCard>
  );
}
