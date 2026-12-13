"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import { getSessionRole } from "@/lib/auth";
import { cn } from "@/lib/cn";

import { OPEN_PALETTE_EVENT } from "./CommandPalette";
import { LogoutButton } from "./LogoutButton";

interface NavItem {
  href: string;
  label: string;
  /** Tracé SVG (feather-style) rendu dans un <path>. */
  icon: string;
  match: (path: string) => boolean;
}

interface NavGroup {
  label: string;
  items: NavItem[];
}

// Refonte : icônes vectorielles (design Claude Design) au lieu des glyphes
// Unicode. Deux groupes sémantiques — Espace de travail / Administration.
const NAV_GROUPS: NavGroup[] = [
  {
    label: "Espace de travail",
    items: [
      {
        href: "/sessions",
        label: "Sessions",
        icon: "M12 2 2 7l10 5 10-5-10-5ZM2 17l10 5 10-5M2 12l10 5 10-5",
        match: (p) =>
          p === "/" ||
          p === "/upload" ||
          (p.startsWith("/sessions") && !p.startsWith("/sessions/compare")),
      },
      {
        href: "/sessions/compare",
        label: "Comparer",
        icon: "M8 3 4 7l4 4M4 7h16M16 21l4-4-4-4M20 17H4",
        match: (p) => p.startsWith("/sessions/compare"),
      },
      {
        href: "/alerts",
        label: "Alertes",
        icon: "M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.94 1.94 0 0 0 3.4 0",
        match: (p) => p.startsWith("/alerts"),
      },
    ],
  },
  {
    label: "Administration",
    items: [
      {
        href: "/projects",
        label: "Projets",
        icon: "M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z",
        match: (p) => p.startsWith("/projects"),
      },
      {
        href: "/integrations",
        label: "Intégrations",
        icon: "M12 22v-5M9 8V2M15 8V2M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z",
        match: (p) => p.startsWith("/integrations"),
      },
      {
        href: "/settings",
        label: "Réglages",
        icon: "M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6",
        match: (p) => p.startsWith("/settings"),
      },
    ],
  },
];

function NavIcon({ path, active }: { path: string; active: boolean }) {
  return (
    <svg
      aria-hidden
      width="15"
      height="15"
      viewBox="0 0 24 24"
      fill="none"
      stroke={active ? "var(--color-blue)" : "var(--color-text-5)"}
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="shrink-0"
    >
      <path d={path} />
    </svg>
  );
}

function openPalette() {
  window.dispatchEvent(new Event(OPEN_PALETTE_EVENT));
}

/**
 * Pied de sidebar — session réelle uniquement : le rôle vient du cookie
 * non-HttpOnly `la_role` (l'app n'expose pas d'e-mail côté client).
 * Masqué tant qu'aucune session n'est active.
 */
function SidebarUserFooter() {
  const [role, setRole] = useState<string | null>(null);
  useEffect(() => {
    setRole(getSessionRole());
  }, []);
  if (!role) return null;

  return (
    <div className="mt-2 flex items-center gap-2.5 border-t border-[#EEF2F6] px-2 py-2.5">
      <span
        aria-hidden
        className="flex h-[26px] w-[26px] items-center justify-center rounded-full bg-[#E9EEF9] text-[11px] font-bold uppercase text-blue"
      >
        {role.slice(0, 2)}
      </span>
      <div className="min-w-0 flex-1">
        <div className="truncate text-[12px] font-semibold capitalize text-text">
          {role}
        </div>
        <LogoutButton />
      </div>
    </div>
  );
}

/**
 * Rail d'icônes compact (design vSession) — remplace la sidebar globale
 * dans le détail d'une session pour laisser la place à la sidebar session.
 */
function MiniRail() {
  return (
    <aside
      role="navigation"
      aria-label="Navigation principale (compacte)"
      className="hidden w-[52px] shrink-0 flex-col items-center gap-1 border-r border-line bg-bg-2 py-3.5 lg:flex"
    >
      <Link
        href="/sessions"
        title="Retour aux sessions"
        className="mb-2.5 flex h-7 w-7 items-center justify-center rounded-[7px] bg-blue text-[13px] font-bold text-white no-underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue focus-visible:ring-offset-2"
      >
        L
      </Link>
      <button
        type="button"
        onClick={openPalette}
        title="Rechercher (⌘K)"
        className="flex h-[34px] w-[34px] items-center justify-center rounded-lg text-text-5 transition hover:bg-[#EEF2F6] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue"
      >
        <svg
          aria-hidden
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
        >
          <circle cx="11" cy="11" r="7" />
          <path d="m21 21-4.3-4.3" />
        </svg>
      </button>
      {NAV_GROUPS.flatMap((g) => g.items).map((it) => (
        <Link
          key={it.href}
          href={it.href}
          title={it.label}
          className="flex h-[34px] w-[34px] items-center justify-center rounded-lg no-underline transition hover:bg-[#EEF2F6] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue"
        >
          <svg
            aria-hidden
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke={
              it.href === "/sessions"
                ? "var(--color-blue)"
                : "var(--color-text-5)"
            }
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d={it.icon} />
          </svg>
        </Link>
      ))}
    </aside>
  );
}

export function GlobalSidebar() {
  const pathname = usePathname() ?? "/";
  // Phase 5.5 (audit UX responsive) — sous `lg`, la sidebar devient un drawer.
  const [open, setOpen] = useState(false);

  useEffect(() => {
    setOpen(false);
  }, [pathname]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  // Détail d'une session (design vSession) : rail d'icônes compact sur
  // desktop, la sidebar session prenant la colonne large. Le drawer mobile
  // reste inchangé (header hamburger ci-dessous).
  const inSessionDetail =
    /^\/sessions\/[^/]+/.test(pathname) && !pathname.startsWith("/sessions/compare");

  if (inSessionDetail && !open) {
    return (
      <>
        <div className="fixed inset-x-0 top-0 z-30 flex h-14 items-center gap-3 border-b border-line bg-bg-2 px-3 lg:hidden">
          <button
            type="button"
            aria-label="Ouvrir la navigation"
            aria-expanded={false}
            aria-controls="global-sidebar"
            onClick={() => setOpen(true)}
            className="flex h-9 w-9 items-center justify-center rounded-md border border-line-2 text-lg text-text-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue"
          >
            <span aria-hidden>☰</span>
          </button>
          <Link
            href="/"
            className="flex items-center gap-2 rounded-md no-underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue"
          >
            <span
              aria-hidden
              className="flex h-6 w-6 items-center justify-center rounded-md bg-blue text-xs font-bold text-white"
            >
              L
            </span>
            <span className="text-[13px] font-bold tracking-tight text-text">
              Logs Analyzer
            </span>
          </Link>
        </div>
        <MiniRail />
      </>
    );
  }

  return (
    <>
      {/* Header mobile : hamburger + marque, fixe. `.main` compense via pt-14. */}
      <div className="fixed inset-x-0 top-0 z-30 flex h-14 items-center gap-3 border-b border-line bg-bg-2 px-3 lg:hidden">
        <button
          type="button"
          aria-label={open ? "Fermer la navigation" : "Ouvrir la navigation"}
          aria-expanded={open}
          aria-controls="global-sidebar"
          onClick={() => setOpen((v) => !v)}
          className="flex h-9 w-9 items-center justify-center rounded-md border border-line-2 text-lg text-text-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue"
        >
          <span aria-hidden>{open ? "✕" : "☰"}</span>
        </button>
        <Link
          href="/"
          className="flex items-center gap-2 rounded-md no-underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue"
        >
          <span
            aria-hidden
            className="flex h-6 w-6 items-center justify-center rounded-md bg-blue text-xs font-bold text-white"
          >
            L
          </span>
          <span className="text-[13px] font-bold tracking-tight text-text">
            Logs Analyzer
          </span>
        </Link>
      </div>

      {open && (
        <div
          aria-hidden
          onClick={() => setOpen(false)}
          className="fixed inset-0 z-40 bg-[rgba(16,24,40,0.42)] lg:hidden"
        />
      )}

      <aside
        id="global-sidebar"
        role="navigation"
        aria-label="Navigation principale"
        className={cn(
          "w-[212px] flex-col gap-1 border-r border-line bg-bg-2 px-2.5 py-3.5",
          open ? "fixed inset-y-0 left-0 z-50 flex overflow-y-auto" : "hidden",
          "lg:sticky lg:top-0 lg:z-auto lg:flex lg:h-screen lg:shrink-0 lg:overflow-y-visible",
        )}
      >
        <Link
          href="/"
          className="mb-3.5 flex items-center gap-2.5 rounded-md px-2 pb-3.5 pt-0.5 no-underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue"
        >
          <span
            aria-hidden
            className="flex h-[26px] w-[26px] items-center justify-center rounded-[7px] bg-blue text-[13px] font-bold text-white"
          >
            L
          </span>
          <span>
            <span className="block text-[13px] font-bold tracking-tight text-text">
              Logs Analyzer
            </span>
            <span className="block text-[9.5px] uppercase tracking-[0.14em] text-text-5">
              Crawl Observatory
            </span>
          </span>
        </Link>

        <Link
          href="/upload"
          aria-label="Créer une nouvelle session de logs"
          className={cn(
            "mb-3.5 flex items-center justify-center gap-1.5 rounded-[7px] px-2.5 py-2",
            "bg-blue text-[12.5px] font-semibold text-white no-underline",
            "transition hover:brightness-110",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue focus-visible:ring-offset-2 focus-visible:ring-offset-bg-2",
          )}
        >
          <svg
            aria-hidden
            width="13"
            height="13"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.4"
            strokeLinecap="round"
          >
            <path d="M12 5v14M5 12h14" />
          </svg>
          Nouvelle session
        </Link>

        <button
          type="button"
          onClick={openPalette}
          className={cn(
            "mb-1.5 flex items-center gap-1.5 rounded-[7px] border border-line px-2.5 py-1.5",
            "bg-bg-3 text-[12px] font-medium text-text-4",
            "transition hover:border-line-2 hover:text-text-3",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue",
          )}
        >
          <svg
            aria-hidden
            width="13"
            height="13"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
          >
            <circle cx="11" cy="11" r="7" />
            <path d="m21 21-4.3-4.3" />
          </svg>
          Rechercher…
          <span className="ui-mono ml-auto rounded bg-[#EEF2F6] px-1.5 py-px text-[10px] text-text-4">
            ⌘K
          </span>
        </button>

        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            <div className="px-2 pb-1 pt-2.5 text-[9.5px] font-bold uppercase tracking-[0.13em] text-text-5">
              {group.label}
            </div>
            {group.items.map((it) => {
              const active = it.match(pathname);
              return (
                <Link
                  key={it.href}
                  href={it.href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "flex items-center gap-2.5 rounded-[7px] px-2.5 py-[7px]",
                    "text-[13px] no-underline transition-colors",
                    "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue",
                    active
                      ? "bg-[#E9EEF9] font-semibold text-[#16233B]"
                      : "font-medium text-text-3 hover:text-text",
                  )}
                >
                  <NavIcon path={it.icon} active={active} />
                  {it.label}
                </Link>
              );
            })}
          </div>
        ))}

        <div className="flex-1" />

        <SidebarUserFooter />
      </aside>
    </>
  );
}
