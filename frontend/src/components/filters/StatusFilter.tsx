"use client";

/**
 * T-F-24 — Filtre par classe de status code.
 *
 * Stocké en URL : `?status=4xx`.
 */

import { Select } from "@/components/ui";

export interface StatusFilterProps {
  value: string;
  onChange: (next: string) => void;
}

const OPTIONS = [
  { value: "", label: "Tous" },
  { value: "2xx", label: "2xx" },
  { value: "3xx", label: "3xx" },
  { value: "4xx", label: "4xx" },
  { value: "5xx", label: "5xx" },
];

export function StatusFilter({ value, onChange }: StatusFilterProps) {
  return (
    <div className="flex flex-col gap-1.5">
      <label
        htmlFor="filter-status"
        className="text-[10px] font-bold uppercase tracking-[0.16em] text-text-4"
      >
        Status
      </label>
      <Select
        id="filter-status"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-32"
        aria-label="Filtre status code"
      >
        {OPTIONS.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </Select>
    </div>
  );
}
