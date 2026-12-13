"use client";

/**
 * T-F-24 — FilterBar composable, sync URL via nuqs.
 *
 * Usage :
 *   <FilterBar facets={["period", "bot", "status", "urlPattern"]} />
 *
 * Permet le partage d'URL = partage d'état d'analyse complet.
 */

import { Button } from "@/components/ui";
import { useFiltersFromUrl, type Period } from "@/hooks/useFiltersFromUrl";

import { BotFilter } from "./BotFilter";
import { DateRangePicker } from "./DateRangePicker";
import { StatusFilter } from "./StatusFilter";
import { UrlPatternFilter } from "./UrlPatternFilter";

export type Facet = "period" | "bot" | "status" | "urlPattern";

export interface FilterBarProps {
  /** Liste des facettes à afficher. Default toutes. */
  facets?: Facet[];
  className?: string;
}

export function FilterBar({
  facets = ["period", "bot", "status", "urlPattern"],
  className,
}: FilterBarProps) {
  const { period, bot, status, urlPattern, from, to, set, reset, isDirty } =
    useFiltersFromUrl();

  return (
    <section
      className={
        "flex flex-wrap items-end gap-4 rounded-xl border border-line bg-bg-2 p-4 " +
        (className ?? "")
      }
      aria-label="Filtres"
    >
      {facets.includes("period") && (
        <DateRangePicker
          period={period as Period}
          from={from}
          to={to}
          onChange={(next) =>
            set({
              period: next.period,
              from: next.from ?? from,
              to: next.to ?? to,
            })
          }
        />
      )}
      {facets.includes("bot") && (
        <BotFilter value={bot} onChange={(v) => set({ bot: v })} />
      )}
      {facets.includes("status") && (
        <StatusFilter value={status} onChange={(v) => set({ status: v })} />
      )}
      {facets.includes("urlPattern") && (
        <UrlPatternFilter
          value={urlPattern}
          onChange={(v) => set({ urlPattern: v })}
        />
      )}
      {isDirty && (
        <Button variant="ghost" size="sm" type="button" onClick={() => reset()}>
          Réinitialiser
        </Button>
      )}
    </section>
  );
}
