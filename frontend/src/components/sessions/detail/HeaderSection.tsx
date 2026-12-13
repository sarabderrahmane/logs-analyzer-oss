/**
 * T-F-23 — Header de la page détail session.
 *
 * Server component synchrone : reçoit la session déjà fetched par
 * le parent (pas de Suspense ici, le header doit s'afficher en 1er).
 *
 * UX-pass : actions séparées de la navigation (« ← Sessions » devient
 * un lien discret en eyebrow), suppression du doublon
 * « + Nouvelle session » (déjà disponible en sidebar globale), seules
 * les actions réelles (Enrichir CSV / Supprimer) restent dans le
 * header. Les badges status redondants avec les KPI cards juste en
 * dessous sont retirés — seul le statut session est conservé.
 */

import Link from "next/link";

import { SessionActions } from "@/components/sessions/SessionActions";
import { StatusBadge } from "@/components/ui";
import { sessionStatusMeta } from "@/components/dashboard/status";
import { type Session } from "@/lib/api";

interface Props {
  session: Session;
}

function formatDate(value: string | null | undefined): string | null {
  if (!value) return null;
  return new Date(value).toLocaleDateString("fr-FR", {
    day: "2-digit",
    month: "long",
    year: "numeric",
  });
}

export function HeaderSection({ session }: Props) {
  const meta = sessionStatusMeta(session.status);
  const startedLabel = formatDate(session.window_start) ?? "—";
  const endedLabel = formatDate(session.window_end);

  return (
    <header className="flex flex-wrap items-start justify-between gap-6 border-b border-line bg-bg-2 px-8 py-5">
      <div className="min-w-0 flex-1">
        <div className="mb-1.5 flex items-center gap-3 text-[10px] font-semibold uppercase tracking-[0.16em] text-text-4">
          <Link
            href="/sessions"
            className="rounded-sm text-text-3 no-underline hover:text-text-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue"
          >
            ← Sessions
          </Link>
          <span aria-hidden="true">·</span>
          <span>
            {startedLabel}
            {endedLabel ? ` → ${endedLabel}` : ""}
          </span>
          <span aria-hidden="true">·</span>
          <StatusBadge tone={meta.tone}>{meta.label}</StatusBadge>
          {session.crawlobserver_status === "triggered" && (
            <span
              className="rounded border border-cyan/30 bg-cyan/5 px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wider text-cyan"
              title={`Crawl CrawlObserver lance${
                session.crawlobserver_session_id
                  ? ` (${session.crawlobserver_session_id.slice(0, 8)}...)`
                  : ""
              }`}
            >
              crawl
            </span>
          )}
          {session.crawlobserver_status === "failed" && (
            <span
              className="rounded border border-red-2/40 bg-red/5 px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wider text-red"
              title="Le declenchement du crawl CrawlObserver a echoue"
            >
              crawl ✗
            </span>
          )}
          {session.gsc_property && (
            <span
              className="rounded border border-blue/30 bg-blue/5 px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wider text-blue"
              title={`GSC : ${session.gsc_property}`}
            >
              gsc
            </span>
          )}
        </div>
        <h1 className="m-0 break-words text-[22px] font-bold tracking-tight text-text">
          {session.label}
        </h1>
        <div className="ui-mono mt-1 text-[12px] text-text-3">
          {session.site_url}
        </div>
      </div>
      <SessionActions sessionId={session.id} sessionLabel={session.label} />
    </header>
  );
}
