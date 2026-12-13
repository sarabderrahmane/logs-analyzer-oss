"use client";

/**
 * T-F-24 — Multi-select bot families.
 *
 * Stocké en URL en CSV : `?bot=googlebot,gptbot`. Permet de partager une URL
 * avec un set de bots filtrés.
 */

import { Select } from "@/components/ui";

const COMMON_BOTS = [
  "googlebot",
  "bingbot",
  "yandexbot",
  "applebot",
  "gptbot",
  "claudebot",
  "perplexitybot",
  "ccbot",
];

export interface BotFilterProps {
  value: string;
  onChange: (next: string) => void;
}

export function BotFilter({ value, onChange }: BotFilterProps) {
  return (
    <div className="flex flex-col gap-1.5">
      <label
        htmlFor="filter-bot"
        className="text-[10px] font-bold uppercase tracking-[0.16em] text-text-4"
      >
        Bot family
      </label>
      <Select
        id="filter-bot"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-44"
        aria-label="Bot family"
      >
        <option value="">Tous</option>
        {COMMON_BOTS.map((b) => (
          <option key={b} value={b}>
            {b}
          </option>
        ))}
      </Select>
    </div>
  );
}
