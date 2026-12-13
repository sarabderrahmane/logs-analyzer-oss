/**
 * Palette de commandes (⌘K) — refonte Logs Analyzer.
 *
 * Ouvre un modal de recherche/navigation rapide depuis n'importe où dans la
 * chrome : raccourci clavier ⌘K / Ctrl+K, bouton « Rechercher… » de la
 * sidebar (via l'évènement window `la:open-palette`), et fermeture par Escape
 * ou clic sur l'overlay. Les destinations sont les routes réelles de l'app —
 * pas de liens factices.
 */

"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { cn } from "@/lib/cn";

/** Évènement custom émis par la sidebar pour ouvrir la palette au clic. */
export const OPEN_PALETTE_EVENT = "la:open-palette";

type Kind = "Page" | "Action" | "Admin";

interface PaletteItem {
  kind: Kind;
  label: string;
  hint?: string;
  href: string;
}

const ITEMS: PaletteItem[] = [
  { kind: "Page", label: "Sessions", hint: "toutes les analyses", href: "/sessions" },
  { kind: "Page", label: "Comparer deux périodes", hint: "deltas KPI", href: "/sessions/compare" },
  { kind: "Page", label: "Alertes", hint: "surveillance continue", href: "/alerts" },
  { kind: "Action", label: "Nouvelle session", hint: "importer des logs", href: "/upload" },
  { kind: "Admin", label: "Projets", hint: "sites & équipes", href: "/projects" },
  { kind: "Admin", label: "Intégrations", hint: "GSC, exports…", href: "/integrations" },
  { kind: "Admin", label: "Réglages", hint: "profil & clés API", href: "/settings" },
];

/** Teintes des badges de type, alignées sur les tokens du thème. */
const KIND_BADGE: Record<Kind, string> = {
  Page: "bg-blue/10 text-blue",
  Action: "bg-amber/10 text-amber",
  Admin: "bg-text-4/15 text-text-3",
};

export function CommandPalette() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const close = useCallback(() => {
    setOpen(false);
    setQuery("");
    setActive(0);
  }, []);

  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return ITEMS;
    return ITEMS.filter(
      (it) =>
        it.label.toLowerCase().includes(q) ||
        it.kind.toLowerCase().includes(q) ||
        (it.hint ?? "").toLowerCase().includes(q),
    );
  }, [query]);

  const go = useCallback(
    (item: PaletteItem) => {
      close();
      router.push(item.href);
    },
    [close, router],
  );

  // ⌘K / Ctrl+K pour basculer, Escape pour fermer + évènement sidebar.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((v) => !v);
        setQuery("");
        setActive(0);
      } else if (e.key === "Escape" && open) {
        close();
      }
    };
    const onOpen = () => {
      setOpen(true);
      setQuery("");
      setActive(0);
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener(OPEN_PALETTE_EVENT, onOpen);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(OPEN_PALETTE_EVENT, onOpen);
    };
  }, [open, close]);

  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open]);

  // Clamp la sélection quand la liste filtrée rétrécit.
  useEffect(() => {
    setActive((a) => Math.min(a, Math.max(0, results.length - 1)));
  }, [results.length]);

  if (!open) return null;

  return (
    <div
      role="presentation"
      onClick={close}
      className="fixed inset-0 z-[100] flex items-start justify-center bg-[rgba(16,24,40,0.42)] pt-[110px]"
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Recherche & navigation rapide"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setActive((a) => Math.min(a + 1, results.length - 1));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((a) => Math.max(a - 1, 0));
          } else if (e.key === "Enter" && results[active]) {
            e.preventDefault();
            go(results[active]);
          }
        }}
        className="w-[580px] max-w-[92vw] overflow-hidden rounded-xl bg-bg-2 shadow-[0_24px_64px_rgba(16,24,40,0.35)]"
      >
        <div className="flex items-center gap-2.5 border-b border-[#EEF2F6] px-4">
          <svg
            width="15"
            height="15"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            aria-hidden
            className="text-text-4"
          >
            <circle cx="11" cy="11" r="7" />
            <path d="m21 21-4.3-4.3" />
          </svg>
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Page, session, action…"
            className="flex-1 border-none bg-transparent py-3.5 text-[14px] text-text outline-none placeholder:text-text-5"
          />
          <span className="ui-mono rounded bg-[#EEF2F6] px-1.5 py-0.5 text-[10px] text-text-4">
            esc
          </span>
        </div>
        <div className="max-h-[350px] overflow-y-auto p-1.5">
          {results.map((it, i) => (
            <button
              key={it.href}
              type="button"
              onMouseMove={() => setActive(i)}
              onClick={() => go(it)}
              className={cn(
                "flex w-full items-center gap-2.5 rounded-md px-2.5 py-2.5 text-left text-[12.5px]",
                i === active ? "bg-[#F1F4FB]" : "bg-transparent",
              )}
            >
              <span
                className={cn(
                  "min-w-[62px] rounded px-1.5 py-0.5 text-center text-[10px] font-bold uppercase tracking-wide",
                  KIND_BADGE[it.kind],
                )}
              >
                {it.kind}
              </span>
              <span className="flex-1 truncate text-text">{it.label}</span>
              {it.hint && (
                <span className="whitespace-nowrap text-[11px] text-text-5">
                  {it.hint}
                </span>
              )}
            </button>
          ))}
          {results.length === 0 && (
            <div className="px-4 py-[18px] text-center text-[12.5px] text-text-4">
              Aucun résultat — essayez « alertes », « projet », « session »…
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
