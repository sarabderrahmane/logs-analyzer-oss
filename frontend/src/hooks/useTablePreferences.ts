"use client";

/**
 * T-F-28 — Persistance par-table des préférences DataTable.
 *
 * Persiste `{sorting, columnVisibility, columnSizing, columnPinning}` en
 * localStorage par couple `(scope, tableKey)`. Le scope est typiquement
 * `sessionId` mais peut être n'importe quelle string (`"global"`, etc.).
 *
 * Volontairement minimaliste (pas de Zustand etc.) : un seul useState
 * + un useEffect d'écriture débouncé via setTimeout.
 *
 * SSR-safe : retourne les defaults pendant l'hydratation, lit
 * localStorage uniquement après mount.
 */

import { useEffect, useRef, useState } from "react";
import type {
  ColumnPinningState,
  ColumnSizingState,
  SortingState,
  VisibilityState,
} from "@tanstack/react-table";

export interface TablePreferences {
  sorting: SortingState;
  columnVisibility: VisibilityState;
  columnSizing: ColumnSizingState;
  columnPinning: ColumnPinningState;
}

export const DEFAULT_TABLE_PREFERENCES: TablePreferences = {
  sorting: [],
  columnVisibility: {},
  columnSizing: {},
  columnPinning: { left: [], right: [] },
};

function storageKey(scope: string, tableKey: string): string {
  return `dt-prefs::${scope}::${tableKey}`;
}

function safeParse(raw: string | null): Partial<TablePreferences> | null {
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw);
    if (parsed && typeof parsed === "object") return parsed;
  } catch {
    // ignore
  }
  return null;
}

export function loadTablePreferences(
  scope: string,
  tableKey: string,
): TablePreferences {
  if (typeof window === "undefined") return DEFAULT_TABLE_PREFERENCES;
  const parsed = safeParse(window.localStorage.getItem(storageKey(scope, tableKey)));
  return {
    sorting: parsed?.sorting ?? DEFAULT_TABLE_PREFERENCES.sorting,
    columnVisibility:
      parsed?.columnVisibility ?? DEFAULT_TABLE_PREFERENCES.columnVisibility,
    columnSizing: parsed?.columnSizing ?? DEFAULT_TABLE_PREFERENCES.columnSizing,
    columnPinning:
      parsed?.columnPinning ?? DEFAULT_TABLE_PREFERENCES.columnPinning,
  };
}

export function saveTablePreferences(
  scope: string,
  tableKey: string,
  prefs: TablePreferences,
): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(
      storageKey(scope, tableKey),
      JSON.stringify(prefs),
    );
  } catch {
    // QuotaExceeded ou storage désactivé : on ignore
  }
}

export interface UseTablePreferencesOptions {
  /** Si false, désactive complètement la persistance (équivaut à un useState pur). */
  enabled?: boolean;
  /** Délai d'écriture en ms après le dernier changement. Default 200ms. */
  debounceMs?: number;
}

export type TablePreferencesSetter = (
  next: TablePreferences | ((prev: TablePreferences) => TablePreferences),
) => void;

export function useTablePreferences(
  scope: string,
  tableKey: string,
  options: UseTablePreferencesOptions = {},
): [TablePreferences, TablePreferencesSetter] {
  const enabled = options.enabled ?? true;
  const debounceMs = options.debounceMs ?? 200;

  const [prefs, setPrefs] = useState<TablePreferences>(
    DEFAULT_TABLE_PREFERENCES,
  );

  // Hydratation : on lit localStorage après mount pour rester SSR-safe.
  const hydrated = useRef(false);
  useEffect(() => {
    if (!enabled) return;
    if (hydrated.current) return;
    hydrated.current = true;
    setPrefs(loadTablePreferences(scope, tableKey));
  }, [enabled, scope, tableKey]);

  // Écriture débouncée
  useEffect(() => {
    if (!enabled) return;
    if (!hydrated.current) return;
    const handle = setTimeout(() => {
      saveTablePreferences(scope, tableKey, prefs);
    }, debounceMs);
    return () => clearTimeout(handle);
  }, [enabled, scope, tableKey, prefs, debounceMs]);

  return [prefs, setPrefs];
}
