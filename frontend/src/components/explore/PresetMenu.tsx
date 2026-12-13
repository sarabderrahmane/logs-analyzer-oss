"use client";

/**
 * T-F-34 — PresetMenu : 12 analyses SEO 1-clic.
 *
 * Click sur un preset → builder le QueryState correspondant et le
 * pousser via `onApply`. Les filtres apparaissent ensuite dans le
 * QueryBuilder (le caller fait le state update).
 */

import { PRESETS } from "@/lib/presets";
import type { QueryState } from "@/lib/queryBuilder/types";

export interface PresetMenuProps {
  onApply: (state: QueryState) => void;
}

export function PresetMenu({ onApply }: PresetMenuProps) {
  return (
    <details className="group relative">
      <summary
        className="inline-flex h-7 cursor-pointer select-none items-center gap-1 rounded-md border border-line bg-bg-2 px-2 text-[11px] font-medium text-text-3 hover:text-text-2 [&::-webkit-details-marker]:hidden"
        aria-label="Presets d'analyse SEO"
      >
        Presets
        <span aria-hidden>{"▾"}</span>
      </summary>
      <div
        role="menu"
        aria-label="Presets d'analyse SEO"
        className="absolute left-0 z-10 mt-1 flex max-h-[420px] min-w-[280px] flex-col gap-0.5 overflow-y-auto rounded-md border border-line bg-bg-2 p-2 shadow-lg"
      >
        {PRESETS.map((preset) => (
          <button
            key={preset.id}
            type="button"
            role="menuitem"
            onClick={() => onApply(preset.build())}
            className="flex flex-col items-start gap-0.5 rounded px-2 py-1.5 text-left hover:bg-bg-3/40"
          >
            <span className="text-[12px] font-medium text-text">
              {preset.name}
            </span>
            <span className="text-[10px] text-text-5">{preset.description}</span>
          </button>
        ))}
      </div>
    </details>
  );
}
