"use client";

/**
 * Header de page d'une session — refonte fidèle au design Claude Design.
 *
 * Rangée 1 : titre + description de la section active, actions à droite
 * (actions réelles de session + Rapport client + Comparer).
 * Rangée 2 : barre de filtres chrome-level — période, chips bots, segment,
 * motif d'URL. Période / bot / motif sont portés par l'URL (partageables) ;
 * le segment réutilise le mécanisme existant (SessionSegmentPicker).
 * Rangée 3 : onglets pilules de la section (si elle en définit).
 */

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { cn } from "@/lib/cn";
import { type Session } from "@/lib/api";

import { SessionActions } from "./SessionActions";
import { SessionSegmentPicker } from "./SessionSegmentPicker";
import { activeSection, currentSuffix, sessionHref } from "./sessionNav";

const RANGES = [
  { value: "30", label: "30 derniers jours" },
  { value: "7", label: "7 derniers jours" },
  { value: "14", label: "14 derniers jours" },
  { value: "all", label: "Période complète" },
] as const;

const BOT_CHIPS = [
  { value: "all", label: "Tous bots" },
  { value: "googlebot", label: "Googlebot" },
  { value: "bingbot", label: "Bingbot" },
  { value: "ia", label: "IA" },
] as const;

function FilterBar({ session }: { session: Session }) {
  const router = useRouter();
  const pathname = usePathname() ?? "";
  const searchParams = useSearchParams();
  const [urlLike, setUrlLike] = useState(searchParams.get("url_like") ?? "");

  const setParam = (key: string, value: string, defaultValue: string) => {
    const qs = new URLSearchParams(searchParams.toString());
    if (value === defaultValue) qs.delete(key);
    else qs.set(key, value);
    const s = qs.toString();
    router.replace(s ? `${pathname}?${s}` : pathname);
  };

  const range = searchParams.get("range") ?? "30";
  const bot = searchParams.get("bot") ?? "all";

  return (
    <div className="flex flex-wrap items-center gap-2.5 py-3">
      <select
        aria-label="Période analysée"
        value={range}
        onChange={(e) => setParam("range", e.target.value, "30")}
        className="rounded-[7px] border border-line-2 bg-bg-2 px-2 py-1.5 text-[12px] font-semibold text-text-2"
      >
        {RANGES.map((r) => (
          <option key={r.value} value={r.value}>
            {r.label}
          </option>
        ))}
      </select>
      <div className="flex gap-[5px]">
        {BOT_CHIPS.map((c) => {
          const on = bot === c.value;
          return (
            <button
              key={c.value}
              type="button"
              onClick={() => setParam("bot", c.value, "all")}
              className={cn(
                "whitespace-nowrap rounded-[7px] border px-2.5 py-[5px] text-[12px] font-semibold transition",
                on
                  ? "border-blue bg-blue text-white"
                  : "border-line-2 bg-bg-2 text-text-3 hover:bg-[#f6f8fb]",
              )}
            >
              {c.label}
            </button>
          );
        })}
      </div>
      <SessionSegmentPicker sessionId={session.id} />
      <input
        value={urlLike}
        onChange={(e) => setUrlLike(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") setParam("url_like", urlLike.trim(), "");
        }}
        placeholder="Filtrer par motif d'URL…"
        className="ui-mono w-[190px] rounded-[7px] border border-line-2 bg-bg-2 px-2.5 py-1.5 text-[12px] text-text-2 placeholder:text-text-5"
      />
      <div className="flex-1" />
      <Link
        href={sessionHref(session.id, "tools/segments")}
        className="whitespace-nowrap rounded-[7px] border border-line-2 bg-bg-2 px-[11px] py-1.5 text-[11.5px] font-semibold text-text-3 no-underline transition hover:bg-[#f6f8fb]"
      >
        Enregistrer comme segment
      </Link>
    </div>
  );
}

export function SessionPageHeader({ session }: { session: Session }) {
  const pathname = usePathname() ?? "";
  const section = activeSection(session.id, pathname);
  const suffix = currentSuffix(session.id, pathname);

  // Le rapport client a sa propre mise en page plein écran, sans chrome.
  if (suffix.startsWith("tools/report")) return null;

  const title = section?.title ?? session.label;
  const description = section?.description ?? "";

  return (
    <>
      <div className="border-b border-line bg-bg-2 px-[26px] pt-4">
        <div className="flex items-start justify-between gap-4">
          <div className="flex flex-wrap items-baseline gap-2.5">
            <h1 className="m-0 text-[18px] font-bold tracking-[-0.02em] text-text">
              {title}
            </h1>
            {description && (
              <span className="text-[12px] text-text-4">{description}</span>
            )}
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            <Suspense>
              <SessionActions sessionId={session.id} sessionLabel={session.label} />
            </Suspense>
            <Link
              href={sessionHref(session.id, "tools/report")}
              className="whitespace-nowrap rounded-[7px] border border-line-2 bg-bg-2 px-3 py-1.5 text-[12px] font-semibold text-text-2 no-underline transition hover:bg-[#f6f8fb]"
            >
              Rapport client
            </Link>
            <Link
              href="/sessions/compare"
              className="whitespace-nowrap rounded-[7px] border border-line-2 bg-bg-2 px-3 py-1.5 text-[12px] font-semibold text-text-2 no-underline transition hover:bg-[#f6f8fb]"
            >
              Comparer
            </Link>
          </div>
        </div>
        <Suspense>
          <FilterBar session={session} />
        </Suspense>
      </div>

      {section?.tabs && (
        <div className="flex flex-wrap gap-1.5 px-[26px] pb-0 pt-[18px]">
          {section.tabs.map((tab) => {
            const active =
              suffix === tab.suffix ||
              (tab.suffix !== section.defaultSuffix &&
                suffix.startsWith(`${tab.suffix}/`));
            return (
              <Link
                key={tab.suffix}
                href={sessionHref(session.id, tab.suffix)}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "whitespace-nowrap rounded-[7px] border px-3 py-[5px] text-[12px] font-semibold no-underline transition",
                  active
                    ? "border-blue bg-blue text-white"
                    : "border-line-2 bg-bg-2 text-text-3 hover:bg-[#f6f8fb]",
                )}
              >
                {tab.label}
              </Link>
            );
          })}
        </div>
      )}
    </>
  );
}
