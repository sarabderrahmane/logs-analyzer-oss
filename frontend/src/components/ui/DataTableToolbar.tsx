"use client";

/**
 * T-F-28 — Barre d'outils DataTable v2 : show/hide columns + reset prefs.
 *
 * Volontairement minimal (pas de Radix Popover) : `<details>` natif
 * suffit pour la fonctionnalité, est accessible clavier par défaut, et
 * n'ajoute rien au bundle.
 */

import { useId } from "react";
import type { Table } from "@tanstack/react-table";

import { Button } from "./Button";
import { cn } from "@/lib/cn";

export interface DataTableToolbarProps<TData> {
  table: Table<TData>;
  /** Callback pour reset les préférences (sort/visibility/pinning/sizing). */
  onReset?: () => void;
  className?: string;
}

export function DataTableToolbar<TData>({
  table,
  onReset,
  className,
}: DataTableToolbarProps<TData>) {
  const menuId = useId();
  const allColumns = table.getAllLeafColumns();

  return (
    <div
      className={cn(
        "flex items-center gap-2",
        className,
      )}
      role="toolbar"
      aria-label="Options du tableau"
    >
      <details className="group relative">
        <summary
          className="inline-flex h-7 cursor-pointer select-none items-center gap-1 rounded-md border border-line bg-bg-2 px-2 text-[11px] font-medium text-text-3 hover:text-text-2 [&::-webkit-details-marker]:hidden"
          aria-controls={menuId}
        >
          Colonnes
          <span aria-hidden>{"▾"}</span>
        </summary>
        <div
          id={menuId}
          role="menu"
          aria-label="Visibilité des colonnes"
          className="absolute right-0 z-10 mt-1 flex min-w-[180px] flex-col gap-0.5 rounded-md border border-line bg-bg-2 p-2 shadow-lg"
        >
          {allColumns
            .filter((c) => c.getCanHide())
            .map((column) => {
              const id = `${menuId}-col-${column.id}`;
              return (
                <label
                  key={column.id}
                  htmlFor={id}
                  role="menuitemcheckbox"
                  aria-checked={column.getIsVisible()}
                  className="flex cursor-pointer items-center gap-2 rounded px-2 py-1 text-[12px] text-text-2 hover:bg-bg-3/40"
                >
                  <input
                    id={id}
                    type="checkbox"
                    checked={column.getIsVisible()}
                    onChange={(e) =>
                      column.toggleVisibility(e.target.checked)
                    }
                    className="h-3.5 w-3.5"
                  />
                  <span className="truncate">
                    {typeof column.columnDef.header === "string"
                      ? column.columnDef.header
                      : column.id}
                  </span>
                </label>
              );
            })}
        </div>
      </details>

      {onReset && (
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={onReset}
          aria-label="Réinitialiser les préférences du tableau"
        >
          Reset
        </Button>
      )}
    </div>
  );
}
