"use client";

/**
 * T-F-49 — SessionPicker : sélecteur de session à partir de la liste.
 */
import { useSessions } from "@/hooks/queries/useSessions";

interface Props {
  value: string;
  onChange: (id: string) => void;
  label: string;
  excludeId?: string;
}

export function SessionPicker({ value, onChange, label, excludeId }: Props) {
  const { data, isLoading } = useSessions({ per_page: 100 });
  const items = (data?.items ?? []).filter((s) => s.id !== excludeId);
  return (
    <label className="flex flex-col gap-1 text-[11px] text-text-3">
      <span className="font-semibold uppercase tracking-wider text-text-4">
        {label}
      </span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        disabled={isLoading}
        className="rounded border border-line bg-bg-2 px-2 py-1.5 text-[13px] text-text"
      >
        <option value="">— Choisir une session —</option>
        {items.map((s) => (
          <option key={s.id} value={s.id}>
            {s.label} — {s.site_url}
          </option>
        ))}
      </select>
    </label>
  );
}
