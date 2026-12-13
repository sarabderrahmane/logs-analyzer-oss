"use client";

/**
 * Sidebar de session — refonte fidèle au design Claude Design.
 *
 * Carte session en tête (retour, label, URL, statut, période) puis les
 * groupes Piloter / Analyser / Atelier & confiance. L'item actif porte la
 * pilule bleu clair ; les badges (ex. « ! ») signalent un point d'attention.
 *
 * Desktop : colonne sticky 222px. Mobile : bloc repliable au-dessus du
 * contenu (la sidebar globale garde son drawer hamburger).
 */

import Link from "next/link";
import { usePathname } from "next/navigation";

import { StatusBadge } from "@/components/ui";
import { cn } from "@/lib/cn";
import { type Session } from "@/lib/api";

import { SESSION_NAV, activeSection, sessionHref } from "./sessionNav";

const STATUS: Record<
  string,
  { label: string; tone: React.ComponentProps<typeof StatusBadge>["tone"] }
> = {
  processed: { label: "TRAITÉE", tone: "success" },
  processing: { label: "EN COURS", tone: "accent" },
  created: { label: "CRÉÉE", tone: "neutral" },
  failed: { label: "ÉCHEC", tone: "danger" },
};

const shortDate = (v: string | null | undefined) =>
  v
    ? new Date(v).toLocaleDateString("fr-FR", { day: "numeric", month: "short" })
    : null;

function SessionCard({ session }: { session: Session }) {
  const meta = STATUS[session.status] ?? STATUS.created;
  const from = shortDate(session.window_start);
  const to = shortDate(session.window_end);
  return (
    <div className="border-b border-[#EEF2F6] px-3.5 pb-3 pt-4">
      <Link
        href="/sessions"
        className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-text-5 no-underline hover:text-text-3"
      >
        ← Sessions
      </Link>
      <div className="mt-[7px] text-[13.5px] font-bold tracking-[-0.01em] text-text">
        {session.label}
      </div>
      <div className="ui-mono mt-0.5 truncate text-[11px] text-text-3">
        {session.site_url}
      </div>
      <div className="mt-2 flex items-center gap-1.5">
        <StatusBadge tone={meta.tone}>{meta.label}</StatusBadge>
        {from && to && (
          <span className="text-[10.5px] text-text-5">
            {from} → {to}
          </span>
        )}
      </div>
    </div>
  );
}

function NavGroups({ session }: { session: Session }) {
  const pathname = usePathname() ?? "";
  const active = activeSection(session.id, pathname);

  return (
    <nav aria-label="Sections de la session" className="px-2 pb-4 pt-2">
      {SESSION_NAV.map((group) => (
        <div key={group.label}>
          <div className="px-2 pb-1 pt-3 text-[9.5px] font-bold uppercase tracking-[0.13em] text-text-5">
            {group.label}
          </div>
          {group.sections.map((section) => {
            const isActive = active?.key === section.key;
            return (
              <Link
                key={section.key}
                href={sessionHref(session.id, section.defaultSuffix)}
                aria-current={isActive ? "page" : undefined}
                className={cn(
                  "flex w-full items-center justify-between gap-1.5 rounded-[7px] px-2.5 py-[7px]",
                  "text-[13px] no-underline transition-colors",
                  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue",
                  isActive
                    ? "bg-[#E9EEF9] font-semibold text-[#16233B]"
                    : "font-medium text-text-3 hover:text-text",
                )}
              >
                {section.label}
                {section.badge && (
                  <span className="rounded-[10px] bg-[#FDECEA] px-[7px] py-px text-[10px] font-bold text-red">
                    {section.badge}
                  </span>
                )}
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );
}

export function SessionSidebar({ session }: { session: Session }) {
  return (
    <>
      {/* Desktop : colonne sticky. */}
      <aside className="hidden w-[222px] shrink-0 border-r border-line bg-bg-3 lg:block">
        <div className="sticky top-0 max-h-screen overflow-y-auto">
          <SessionCard session={session} />
          <NavGroups session={session} />
        </div>
      </aside>
      {/* Mobile : bloc repliable au-dessus du contenu. */}
      <details className="border-b border-line bg-bg-3 lg:hidden">
        <summary className="cursor-pointer px-4 py-3 text-[13px] font-semibold text-text-2">
          {session.label} — sections
        </summary>
        <SessionCard session={session} />
        <NavGroups session={session} />
      </details>
    </>
  );
}
