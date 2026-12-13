"use client";

/**
 * T-F-53 — Éditeur SQL.
 *
 * Phase 4 ship : <textarea> tabular-nums monospace.
 * Phase 4+ : remplacer le corps par un Monaco dynamic import (~600KB).
 * Le wrapper gère l'API stable (value/onChange/onSubmit) pour permettre
 * la bascule sans toucher au reste de la page.
 */
import { type KeyboardEvent } from "react";

interface Props {
  value: string;
  onChange: (sql: string) => void;
  onSubmit?: () => void;
  readOnly?: boolean;
  placeholder?: string;
}

export function SqlEditor({
  value,
  onChange,
  onSubmit,
  readOnly,
  placeholder,
}: Props) {
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    // Ctrl/Cmd + Enter → exécuter
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      onSubmit?.();
    }
  };

  return (
    <div className="flex flex-col gap-1">
      <label className="text-[10px] uppercase tracking-wider text-text-4">
        Éditeur SQL — Ctrl+Entrée pour exécuter
      </label>
      <textarea
        aria-label="Éditeur SQL"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={onKey}
        readOnly={readOnly}
        placeholder={placeholder ?? "SELECT * FROM hits LIMIT 10;"}
        spellCheck={false}
        rows={12}
        className="block w-full rounded-md border border-line bg-bg-2 p-3 font-mono text-[12px] leading-relaxed text-text focus-visible:border-blue focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue/30"
      />
    </div>
  );
}
