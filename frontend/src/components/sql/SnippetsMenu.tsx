"use client";

/**
 * T-F-53 — Menu déroulant des snippets SQL.
 */
import { SQL_SNIPPETS, type SqlSnippet } from "@/lib/sql/snippets";

interface Props {
  onSelect: (snippet: SqlSnippet) => void;
}

export function SnippetsMenu({ onSelect }: Props) {
  return (
    <label className="flex flex-col gap-1 text-[10px] uppercase tracking-wider text-text-4">
      Snippets ({SQL_SNIPPETS.length})
      <select
        defaultValue=""
        onChange={(e) => {
          const s = SQL_SNIPPETS.find((x) => x.id === e.target.value);
          if (s) onSelect(s);
          e.target.value = "";
        }}
        className="rounded border border-line bg-bg-2 px-2 py-1.5 text-[12px] text-text"
      >
        <option value="">— Choisir un snippet —</option>
        {SQL_SNIPPETS.map((s) => (
          <option key={s.id} value={s.id} title={s.description}>
            {s.label}
          </option>
        ))}
      </select>
    </label>
  );
}
