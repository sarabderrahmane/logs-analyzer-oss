"use client";

/**
 * T-F-24 — Filtre par regex sur les URL paths.
 *
 * Validation client-side : on attrape l'erreur de constructeur RegExp pour
 * afficher un état d'erreur visuel sans crash.
 */

import { useMemo } from "react";

import { Input } from "@/components/ui";
import { cn } from "@/lib/cn";

export interface UrlPatternFilterProps {
  value: string;
  onChange: (next: string) => void;
}

export function UrlPatternFilter({ value, onChange }: UrlPatternFilterProps) {
  const invalid = useMemo(() => {
    if (!value) return false;
    try {
      new RegExp(value);
      return false;
    } catch {
      return true;
    }
  }, [value]);
  return (
    <div className="flex flex-col gap-1.5">
      <label
        htmlFor="filter-url-pattern"
        className="text-[10px] font-bold uppercase tracking-[0.16em] text-text-4"
      >
        URL pattern (regex)
      </label>
      <Input
        id="filter-url-pattern"
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="^/products/"
        className={cn("max-w-xs", invalid && "border-red focus-visible:ring-red")}
        aria-invalid={invalid}
        aria-describedby={invalid ? "url-pattern-error" : undefined}
      />
      {invalid && (
        <span
          id="url-pattern-error"
          role="alert"
          className="text-[11px] text-red"
        >
          Regex invalide.
        </span>
      )}
    </div>
  );
}
