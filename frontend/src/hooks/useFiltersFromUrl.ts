"use client";

/**
 * T-F-24 — Filters synchronisés à l'URL (nuqs).
 *
 * Convention :
 *   const { period, bot, status, urlPattern, set } = useFiltersFromUrl();
 *   // change un filtre → URL change → reload restaure l'état.
 *
 * `period` est un preset court (`7d`, `14d`, `30d`, `90d`, `custom`).
 * Quand `period === "custom"`, `from`/`to` sont les dates ISO YYYY-MM-DD.
 *
 * Tests : voir `useFiltersFromUrl.test.tsx`.
 */

import {
  useQueryStates,
  parseAsString,
  parseAsStringLiteral,
} from "nuqs";

const PERIOD_VALUES = ["7d", "14d", "30d", "90d", "custom"] as const;
export type Period = (typeof PERIOD_VALUES)[number];

export const FILTER_PARSERS = {
  period: parseAsStringLiteral(PERIOD_VALUES).withDefault("30d"),
  bot: parseAsString.withDefault(""),
  status: parseAsString.withDefault(""),
  urlPattern: parseAsString.withDefault(""),
  from: parseAsString.withDefault(""),
  to: parseAsString.withDefault(""),
};

export function useFiltersFromUrl() {
  const [filters, setFilters] = useQueryStates(FILTER_PARSERS, {
    history: "replace",
  });

  return {
    ...filters,
    set: setFilters,
    reset: () =>
      setFilters({
        period: "30d",
        bot: "",
        status: "",
        urlPattern: "",
        from: "",
        to: "",
      }),
    isDirty:
      filters.period !== "30d" ||
      filters.bot !== "" ||
      filters.status !== "" ||
      filters.urlPattern !== "" ||
      filters.from !== "" ||
      filters.to !== "",
  } as const;
}
