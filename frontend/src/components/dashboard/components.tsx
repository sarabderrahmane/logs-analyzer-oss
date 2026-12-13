"use client";

/* T-F-01 — Sidebar morte supprimée (193 lignes). GlobalSidebar.tsx est utilisé
 * en lieu et place dans `(shell)/layout.tsx`.
 *
 * T-F-03 — composants migrés en pur Tailwind (zéro `style={{}}` inline).
 * Les composants ui/* (KpiCard, SectionCard) sont la cible canonique pour
 * les nouveaux écrans ; ces wrappers existent toujours pour la page
 * sessions/[id] tant que T-F-23 (split SSR / client) n'est pas livré.
 */

import { type ReactNode } from "react";

import { cn } from "@/lib/cn";
import { Sparkline } from "./charts";

/* ============================================================================
 * StatCard — renvoie pour /sessions/[id] (gradient + sparkline + delta).
 * ============================================================================ */

const STAT_CARD_TONE_BAR: Record<string, string> = {
  blue: "bg-blue",
  cyan: "bg-cyan",
  emerald: "bg-emerald",
  violet: "bg-violet",
  amber: "bg-amber",
  red: "bg-red",
  pink: "bg-pink",
  muted: "bg-text-5",
};

export type StatCardTone = keyof typeof STAT_CARD_TONE_BAR;

interface StatCardProps {
  label: string;
  value: ReactNode;
  sublabel?: ReactNode;
  /** Token couleur du design system (cf. STAT_CARD_TONE_BAR). */
  tone: StatCardTone;
  delta?: number;
  sparkline?: number[];
  /** Couleur pour la sparkline / delta — passe une CSS var ex. `var(--color-blue)`. */
  sparklineColor?: string;
  big?: boolean;
}

export function StatCard({
  label,
  value,
  sublabel,
  tone,
  delta,
  sparkline,
  sparklineColor,
  big,
}: StatCardProps) {
  return (
    <article
      className={cn(
        "relative overflow-hidden rounded-[10px] border border-line",
        "bg-bg-2",
        big ? "p-5" : "p-4",
      )}
    >
      <span
        aria-hidden
        className={cn(
          "absolute inset-x-0 top-0 h-[2px] opacity-90",
          STAT_CARD_TONE_BAR[tone] ?? "bg-text-5",
        )}
      />
      <div className="flex items-start justify-between gap-2.5">
        <div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-text-4">
          {label}
        </div>
        {sparkline && (
          <Sparkline
            values={sparkline}
            color={sparklineColor ?? "currentColor"}
            width={56}
            height={18}
          />
        )}
      </div>
      <div
        className={cn(
          "mt-2 font-extrabold leading-tight tabular-nums text-text",
          big ? "text-[40px]" : "text-[30px]",
        )}
      >
        {value}
      </div>
      <div className="mt-1.5 flex flex-wrap items-center gap-2.5">
        {sublabel && <div className="text-[11px] text-text-3">{sublabel}</div>}
        {typeof delta === "number" && (
          <div
            className={cn(
              "rounded-sm px-1.5 py-px font-mono text-[11px] font-bold tabular-nums",
              delta < 0
                ? "bg-red/20 text-red"
                : "bg-emerald-2/20 text-emerald",
            )}
          >
            {delta > 0 ? "+" : ""}
            {delta}
          </div>
        )}
      </div>
    </article>
  );
}

/* ============================================================================
 * Card — wrapper Section avec accent optionnel.
 * ============================================================================ */

const CARD_ACCENT_TONE: Record<string, string> = {
  blue: "bg-blue",
  cyan: "bg-cyan",
  emerald: "bg-emerald",
  violet: "bg-violet",
  amber: "bg-amber",
  red: "bg-red",
  pink: "bg-pink",
};

interface CardProps {
  title?: ReactNode;
  sub?: ReactNode;
  action?: ReactNode;
  /** Token couleur du design system (cf. CARD_ACCENT_TONE). */
  accent?: keyof typeof CARD_ACCENT_TONE;
  className?: string;
  children: ReactNode;
}

export function Card({
  title,
  sub,
  action,
  accent,
  className,
  children,
}: CardProps) {
  return (
    <section
      className={cn(
        "relative rounded-xl border border-line bg-bg-2 p-5",
        className,
      )}
    >
      {accent && (
        <span
          aria-hidden
          className={cn(
            "pointer-events-none absolute inset-x-5 top-0 h-px",
            CARD_ACCENT_TONE[accent],
          )}
        />
      )}
      {(title || action) && (
        <header className="mb-4.5 flex items-start justify-between gap-3">
          <div>
            {title && (
              <h2 className="m-0 text-[14px] font-bold tracking-tight text-text">
                {title}
              </h2>
            )}
            {sub && (
              <div className="mt-1 text-[11.5px] text-text-4">{sub}</div>
            )}
          </div>
          {action}
        </header>
      )}
      {children}
    </section>
  );
}

/* ============================================================================
 * Tag — pastille colorée (palette discrète, mappée sur le design system).
 * ============================================================================ */

const TAG_TONE: Record<string, string> = {
  blue: "bg-blue/10 text-blue border-blue/30",
  cyan: "bg-cyan/10 text-cyan border-cyan/30",
  emerald: "bg-emerald/10 text-emerald border-emerald/30",
  violet: "bg-violet/10 text-violet border-violet/30",
  amber: "bg-amber/10 text-amber border-amber/30",
  red: "bg-red/10 text-red border-red-2/40",
  pink: "bg-pink/10 text-pink border-pink/30",
  muted: "bg-line/40 text-text-3 border-line",
};

export type TagTone = keyof typeof TAG_TONE;

interface TagProps extends React.HTMLAttributes<HTMLSpanElement> {
  tone: TagTone;
  children: ReactNode;
  className?: string;
}

export function Tag({ tone, children, className, ...rest }: TagProps) {
  return (
    <span
      className={cn(
        "inline-block whitespace-nowrap rounded-sm border px-2 py-[3px]",
        "font-mono text-[9.5px] font-bold uppercase tracking-[0.06em]",
        TAG_TONE[tone] ?? TAG_TONE.muted,
        className,
      )}
      {...rest}
    >
      {children}
    </span>
  );
}
