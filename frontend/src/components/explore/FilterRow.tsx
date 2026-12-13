"use client";

/**
 * T-F-27 — Une condition de filtre. Champ × opérateur × valeur(s).
 */

import { Button, Input, Select } from "@/components/ui";
import {
  FILTER_FIELDS,
  isValidRegex,
  operatorsForField,
  type FilterCondition,
  type FilterField,
  type FilterOperator,
  type FilterValue,
} from "@/lib/queryBuilder/types";

const FIELD_LABEL: Record<FilterField, string> = {
  url: "URL",
  template: "Template",
  bot: "Bot",
  status: "Status",
  depth: "Profondeur",
  ttfb: "TTFB (ms)",
  hits: "Hits",
  section: "Section",
  host: "Host",
  indexable: "Indexable",
  metric: "Métrique",
};

const OPERATOR_LABEL: Record<FilterOperator, string> = {
  eq: "=",
  in: "in",
  contains: "contient",
  regex: "regex",
  gte: "≥",
  lte: "≤",
  between: "entre",
};

export interface FilterRowProps {
  condition: FilterCondition;
  onChange: (patch: Partial<FilterCondition>) => void;
  onRemove: () => void;
}

export function FilterRow({ condition, onChange, onRemove }: FilterRowProps) {
  const ops = operatorsForField(condition.field);
  const isRegex = condition.operator === "regex" && condition.field === "url";
  const regexInvalid =
    isRegex &&
    typeof condition.value === "string" &&
    !isValidRegex(condition.value);

  return (
    <div
      role="group"
      aria-label={`Filtre ${FIELD_LABEL[condition.field]}`}
      className="flex flex-wrap items-center gap-2 rounded-md border border-line bg-bg p-2"
    >
      <Select
        aria-label="Champ filtré"
        value={condition.field}
        onChange={(e) => {
          const newField = e.target.value as FilterField;
          const allowed = operatorsForField(newField);
          const newOp = allowed.includes(condition.operator)
            ? condition.operator
            : allowed[0];
          onChange({ field: newField, operator: newOp, value: "" });
        }}
        className="w-[100px]"
      >
        {FILTER_FIELDS.map((f) => (
          <option key={f} value={f}>
            {FIELD_LABEL[f]}
          </option>
        ))}
      </Select>

      <Select
        aria-label="Opérateur"
        value={condition.operator}
        onChange={(e) =>
          onChange({ operator: e.target.value as FilterOperator })
        }
        className="w-[88px]"
      >
        {ops.map((op) => (
          <option key={op} value={op}>
            {OPERATOR_LABEL[op]}
          </option>
        ))}
      </Select>

      <ValueInput
        condition={condition}
        onChange={(v) => onChange({ value: v })}
      />

      {regexInvalid && (
        <span
          role="alert"
          className="text-[11px] font-medium text-[var(--color-red,#ef4444)]"
        >
          regex invalide
        </span>
      )}

      <Button
        variant="ghost"
        size="sm"
        type="button"
        aria-label="Supprimer ce filtre"
        onClick={onRemove}
      >
        ✕
      </Button>
    </div>
  );
}

function ValueInput({
  condition,
  onChange,
}: {
  condition: FilterCondition;
  onChange: (value: FilterValue) => void;
}) {
  const { field, operator, value } = condition;
  const numericField =
    field === "status" ||
    field === "depth" ||
    field === "ttfb" ||
    field === "hits";

  if (field === "indexable") {
    return (
      <Select
        aria-label="Valeur"
        className="w-[120px]"
        value={typeof value === "string" ? value : ""}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">indifférent</option>
        <option value="true">oui</option>
        <option value="false">non</option>
      </Select>
    );
  }

  if (operator === "between" && numericField) {
    const arr = Array.isArray(value) ? value : [0, 0];
    return (
      <div className="flex items-center gap-1">
        <Input
          type="number"
          aria-label="Valeur min"
          className="w-20"
          value={String(arr[0] ?? "")}
          onChange={(e) =>
            onChange([Number(e.target.value), Number(arr[1] ?? 0)])
          }
        />
        <span className="text-text-4 text-[11px]">→</span>
        <Input
          type="number"
          aria-label="Valeur max"
          className="w-20"
          value={String(arr[1] ?? "")}
          onChange={(e) =>
            onChange([Number(arr[0] ?? 0), Number(e.target.value)])
          }
        />
      </div>
    );
  }

  if (operator === "in") {
    const csv = Array.isArray(value) ? value.join(",") : String(value ?? "");
    return (
      <Input
        aria-label="Valeurs (séparées par virgule)"
        placeholder="a,b,c"
        className="min-w-[160px] flex-1"
        value={csv}
        onChange={(e) =>
          onChange(
            e.target.value
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean),
          )
        }
      />
    );
  }

  if (numericField) {
    return (
      <Input
        type="number"
        aria-label="Valeur"
        className="w-24"
        value={String(value ?? "")}
        onChange={(e) => onChange(Number(e.target.value))}
      />
    );
  }

  const placeholder =
    operator === "regex"
      ? "ex: ^/blog/"
      : field === "host"
        ? "ex: shop.example.com"
        : field === "metric"
          ? "ex: marge>=50"
          : "ex: produit";
  return (
    <Input
      aria-label="Valeur"
      className="min-w-[160px] flex-1"
      placeholder={placeholder}
      value={typeof value === "string" ? value : ""}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}
