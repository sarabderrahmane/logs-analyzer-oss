"use client";

/**
 * T-F-27 — QueryBuilder composable.
 *
 * Hierarchy : QueryState → groups → conditions
 *   - intra-group combinator : AND / OR (toggle)
 *   - inter-group combinator : AND (V1)
 *
 * Le résultat est un `QueryState` qui se sérialise en backend params via
 * `queryStateToParams` au moment du fetch. Les conditions inutiles (champs
 * non supportés backend V1 comme `depth`/`ttfb`/`hits`) restent visibles
 * mais sont annotées « calculé côté client » pour transparence UX.
 */

import { useMemo } from "react";

import { Button, Eyebrow } from "@/components/ui";
import {
  addCondition,
  addGroup,
  emptyCondition,
  removeCondition,
  removeGroup,
  updateCondition,
  type FilterCondition,
  type QueryState,
} from "@/lib/queryBuilder/types";

import { FilterRow } from "./FilterRow";

export interface QueryBuilderProps {
  value: QueryState;
  onChange: (next: QueryState) => void;
}

export function QueryBuilder({ value, onChange }: QueryBuilderProps) {
  const totalConditions = useMemo(
    () => value.groups.reduce((acc, g) => acc + g.conditions.length, 0),
    [value],
  );

  return (
    <div className="flex flex-col gap-3" aria-label="QueryBuilder">
      <header className="flex items-center justify-between">
        <Eyebrow>Filtres</Eyebrow>
        <span
          className="text-[10px] uppercase tracking-[0.12em] text-text-5"
          aria-live="polite"
        >
          {totalConditions} condition{totalConditions > 1 ? "s" : ""}
        </span>
      </header>

      {value.groups.map((group, idx) => (
        <fieldset
          key={group.id}
          className="rounded-lg border border-line/70 bg-bg-2 p-3"
        >
          <legend className="px-1 text-[10px] uppercase tracking-[0.12em] text-text-4">
            Groupe #{idx + 1} — {group.combinator === "and" ? "ET" : "OU"}
          </legend>

          <div className="mb-2 flex items-center gap-2">
            <Button
              variant="ghost"
              size="sm"
              type="button"
              onClick={() =>
                onChange({
                  ...value,
                  groups: value.groups.map((g) =>
                    g.id === group.id
                      ? {
                          ...g,
                          combinator: g.combinator === "and" ? "or" : "and",
                        }
                      : g,
                  ),
                })
              }
            >
              {group.combinator === "and" ? "Tout (ET)" : "Au moins un (OU)"}
            </Button>
            {value.groups.length > 1 && (
              <Button
                variant="ghost"
                size="sm"
                type="button"
                onClick={() => onChange(removeGroup(value, group.id))}
              >
                Supprimer le groupe
              </Button>
            )}
          </div>

          <div className="flex flex-col gap-2">
            {group.conditions.length === 0 && (
              <p className="px-1 py-2 text-[12px] italic text-text-4">
                Aucun filtre. Cliquer « + Filtre » pour commencer.
              </p>
            )}
            {group.conditions.map((c: FilterCondition) => (
              <FilterRow
                key={c.id}
                condition={c}
                onChange={(patch) =>
                  onChange(updateCondition(value, group.id, c.id, patch))
                }
                onRemove={() =>
                  onChange(removeCondition(value, group.id, c.id))
                }
              />
            ))}
          </div>

          <div className="mt-2 flex justify-start">
            <Button
              variant="subtle"
              size="sm"
              type="button"
              onClick={() => onChange(addCondition(value, group.id))}
            >
              + Filtre
            </Button>
          </div>
        </fieldset>
      ))}

      <Button
        variant="ghost"
        size="sm"
        type="button"
        onClick={() => onChange(addGroup(value))}
      >
        + Groupe (OU)
      </Button>

      {/* a11y : on précise que ces champs sont calculés côté client */}
      <p className="text-[11px] leading-snug text-text-5">
        Les filtres URL / bot / status / section sont envoyés au backend.
        Profondeur / TTFB / hits sont calculés côté client sur les résultats
        renvoyés.
      </p>
    </div>
  );
}

// Helper exporté pour les tests / preset menu : crée une condition ad hoc.
export { emptyCondition };
