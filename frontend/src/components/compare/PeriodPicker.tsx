"use client";

/**
 * T-F-49 — Period picker (start/end date inputs ISO YYYY-MM-DD).
 *
 * Mode optionnel : compare 2 périodes de la même session.
 */
import { Input } from "@/components/ui";

interface Props {
  label: string;
  value: { start: string; end: string };
  onChange: (val: { start: string; end: string }) => void;
}

export function PeriodPicker({ label, value, onChange }: Props) {
  return (
    <fieldset className="flex flex-col gap-1 rounded-md border border-line bg-bg-2 p-3">
      <legend className="px-1 text-[11px] font-semibold uppercase tracking-wider text-text-4">
        {label}
      </legend>
      <div className="flex flex-wrap gap-2">
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Début</span>
          <Input
            type="date"
            value={value.start}
            onChange={(e) => onChange({ ...value, start: e.target.value })}
            className="text-[12px]"
          />
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Fin</span>
          <Input
            type="date"
            value={value.end}
            onChange={(e) => onChange({ ...value, end: e.target.value })}
            className="text-[12px]"
          />
        </label>
      </div>
    </fieldset>
  );
}
