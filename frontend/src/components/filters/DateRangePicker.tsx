"use client";

/**
 * T-F-24 — Date range picker simple (presets + custom).
 *
 * Les presets couvrent 99% des cas d'usage en log analysis SEO. Le mode
 * `custom` expose deux <input type=date> natifs — pas de dépendance
 * react-day-picker pour l'instant (gain bundle ~30KB) ; à upgrader si
 * besoin d'une UI plus riche.
 */

import { Select } from "@/components/ui";
import type { Period } from "@/hooks/useFiltersFromUrl";

const PRESETS: { value: Period; label: string }[] = [
  { value: "7d", label: "7 derniers jours" },
  { value: "14d", label: "14 derniers jours" },
  { value: "30d", label: "30 derniers jours" },
  { value: "90d", label: "90 derniers jours" },
  { value: "custom", label: "Personnalisé" },
];

export interface DateRangePickerProps {
  period: Period;
  from: string;
  to: string;
  onChange: (next: { period: Period; from?: string; to?: string }) => void;
}

export function DateRangePicker({
  period,
  from,
  to,
  onChange,
}: DateRangePickerProps) {
  return (
    <div className="flex flex-col gap-1.5">
      <label
        htmlFor="filter-period"
        className="text-[10px] font-bold uppercase tracking-[0.16em] text-text-4"
      >
        Période
      </label>
      <Select
        id="filter-period"
        value={period}
        onChange={(e) =>
          onChange({ period: e.target.value as Period, from: "", to: "" })
        }
        className="w-44"
        aria-label="Période"
      >
        {PRESETS.map((p) => (
          <option key={p.value} value={p.value}>
            {p.label}
          </option>
        ))}
      </Select>
      {period === "custom" && (
        <div className="flex gap-2">
          <input
            type="date"
            value={from}
            onChange={(e) =>
              onChange({ period: "custom", from: e.target.value, to })
            }
            aria-label="Date de début"
            className="rounded-md border border-line bg-bg px-2 py-1 text-[12px] text-text focus-visible:outline-none focus-visible:border-blue focus-visible:ring-2 focus-visible:ring-blue/30"
          />
          <input
            type="date"
            value={to}
            onChange={(e) =>
              onChange({ period: "custom", from, to: e.target.value })
            }
            aria-label="Date de fin"
            className="rounded-md border border-line bg-bg px-2 py-1 text-[12px] text-text focus-visible:outline-none focus-visible:border-blue focus-visible:ring-2 focus-visible:ring-blue/30"
          />
        </div>
      )}
    </div>
  );
}
