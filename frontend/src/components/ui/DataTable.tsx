"use client";

/**
 * T-F-17 + T-F-28 — DataTable réutilisable avec virtualisation TanStack.
 *
 * Conçu pour rendre 50k+ lignes à 60fps :
 *   - `@tanstack/react-table` pour la gestion (sort, columns)
 *   - `@tanstack/react-virtual` pour la virtualisation verticale
 *   - sémantique HTML : `<table>` avec aria-rowcount/aria-colcount pour
 *     les lecteurs d'écran (scroll virtuel masque la majorité du DOM)
 *
 * T-F-28 ajoute (rétrocompatible — props existantes inchangées) :
 *   - multi-column sort (shift+click sur header)
 *   - column pinning left/right (props.persistKey + DataTableToolbar)
 *   - column resize (drag de la bordure droite du header)
 *   - column visibility (DataTableToolbar)
 *   - persistance localStorage `(scope, tableKey)` via useTablePreferences
 *
 * Convention :
 *   const cols = useMemo<ColumnDef<Row>[]>(() => [...], []);
 *   <DataTable data={rows} columns={cols} estimatedRowHeight={36} />
 *   // ou avec persistance :
 *   <DataTable ... persistKey={{ scope: sessionId, tableKey: "top-urls" }} />
 */

import {
  type ColumnDef,
  type ColumnPinningState,
  type ColumnSizingState,
  type SortingState,
  type Updater,
  type VisibilityState,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
} from "@tanstack/react-table";
import { useVirtualizer } from "@tanstack/react-virtual";
import { useCallback, useMemo, useRef, useState, type ReactNode } from "react";

import { cn } from "@/lib/cn";
import {
  DEFAULT_TABLE_PREFERENCES,
  useTablePreferences,
  type TablePreferences,
} from "@/hooks/useTablePreferences";
import { DataTableToolbar } from "./DataTableToolbar";

export interface DataTablePersistKey {
  scope: string;
  tableKey: string;
}

export interface DataTableProps<TData> {
  data: TData[];
  columns: ColumnDef<TData, unknown>[];
  /** Hauteur d'une ligne en px (utilisé par le virtualiseur). Default 36. */
  estimatedRowHeight?: number;
  /** Hauteur max du conteneur scrollable. Default 600px. */
  maxHeight?: number;
  /** État vide custom. */
  empty?: ReactNode;
  /** Tri initial. */
  initialSorting?: SortingState;
  /** Classe CSS custom sur le wrapper. */
  className?: string;
  /** Aria-label pour la table (a11y). */
  ariaLabel?: string;
  /**
   * T-F-28 — Si fourni, persiste les préférences (sort/visibility/pinning/sizing)
   * en localStorage et affiche la toolbar (Colonnes + Reset).
   */
  persistKey?: DataTablePersistKey;
  /** Activer le redimensionnement de colonnes (default true si persistKey). */
  enableResize?: boolean;
  /** Activer le pinning de colonnes (default true si persistKey). */
  enablePinning?: boolean;
  /** Affiche ou non la toolbar. Default true si persistKey. */
  showToolbar?: boolean;
}

function resolveUpdater<T>(updater: Updater<T>, prev: T): T {
  return typeof updater === "function"
    ? (updater as (old: T) => T)(prev)
    : updater;
}

export function DataTable<TData>({
  data,
  columns,
  estimatedRowHeight = 36,
  maxHeight = 600,
  empty,
  initialSorting = [],
  className,
  ariaLabel,
  persistKey,
  enableResize,
  enablePinning,
  showToolbar,
}: DataTableProps<TData>) {
  const persistEnabled = Boolean(persistKey);
  const wantToolbar = showToolbar ?? persistEnabled;
  const wantResize = enableResize ?? persistEnabled;
  const wantPinning = enablePinning ?? persistEnabled;

  // Préférences persistantes (no-op si persistKey absent grâce à enabled=false).
  const [persistedPrefs, setPersistedPrefs] = useTablePreferences(
    persistKey?.scope ?? "noop",
    persistKey?.tableKey ?? "noop",
    { enabled: persistEnabled },
  );

  // En l'absence de persistKey, on tient un state interne.
  const [localPrefs, setLocalPrefs] = useState<TablePreferences>(() => ({
    ...DEFAULT_TABLE_PREFERENCES,
    sorting: initialSorting,
  }));

  const prefs = persistEnabled ? persistedPrefs : localPrefs;
  const setPrefs = persistEnabled ? setPersistedPrefs : setLocalPrefs;

  const setSorting = useCallback(
    (updater: Updater<SortingState>) => {
      setPrefs((p) => ({ ...p, sorting: resolveUpdater(updater, p.sorting) }));
    },
    [setPrefs],
  );
  const setColumnVisibility = useCallback(
    (updater: Updater<VisibilityState>) => {
      setPrefs((p) => ({
        ...p,
        columnVisibility: resolveUpdater(updater, p.columnVisibility),
      }));
    },
    [setPrefs],
  );
  const setColumnSizing = useCallback(
    (updater: Updater<ColumnSizingState>) => {
      setPrefs((p) => ({
        ...p,
        columnSizing: resolveUpdater(updater, p.columnSizing),
      }));
    },
    [setPrefs],
  );
  const setColumnPinning = useCallback(
    (updater: Updater<ColumnPinningState>) => {
      setPrefs((p) => ({
        ...p,
        columnPinning: resolveUpdater(updater, p.columnPinning),
      }));
    },
    [setPrefs],
  );

  const table = useReactTable({
    data,
    columns,
    state: {
      sorting: prefs.sorting,
      columnVisibility: prefs.columnVisibility,
      columnSizing: prefs.columnSizing,
      columnPinning: prefs.columnPinning,
    },
    onSortingChange: setSorting,
    onColumnVisibilityChange: setColumnVisibility,
    onColumnSizingChange: setColumnSizing,
    onColumnPinningChange: setColumnPinning,
    enableMultiSort: true,
    isMultiSortEvent: (e) => (e as unknown as { shiftKey?: boolean }).shiftKey === true,
    enableColumnResizing: wantResize,
    columnResizeMode: "onChange",
    enablePinning: wantPinning,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  const { rows } = table.getRowModel();
  const parentRef = useRef<HTMLDivElement>(null);

  const virtualizer = useVirtualizer({
    count: rows.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => estimatedRowHeight,
    overscan: 8,
  });

  const items = virtualizer.getVirtualItems();
  const totalSize = virtualizer.getTotalSize();

  // En jsdom (tests Vitest), le virtualizer ne peut pas mesurer le DOM —
  // il retourne 0 items même si `rows` est non vide. On retombe alors sur
  // un rendu non-virtualisé (capé à 1000 lignes pour rester safe).
  const fallback =
    items.length === 0 && rows.length > 0
      ? rows.slice(0, 1000).map((_, i) => ({
          index: i,
          start: i * estimatedRowHeight,
          end: (i + 1) * estimatedRowHeight,
          size: estimatedRowHeight,
          key: i,
          lane: 0,
        }))
      : null;
  const renderedItems = fallback ?? items;

  const onReset = useCallback(() => {
    setPrefs({ ...DEFAULT_TABLE_PREFERENCES });
  }, [setPrefs]);

  const toolbar = useMemo(() => {
    if (!wantToolbar) return null;
    return (
      <DataTableToolbar
        table={table}
        onReset={onReset}
        className="justify-end pb-2"
      />
    );
  }, [wantToolbar, table, onReset]);

  if (rows.length === 0 && empty) {
    return (
      <div className={cn("flex flex-col gap-2", className)}>
        {toolbar}
        <div className="rounded-xl border border-line bg-bg-2 p-6 text-center text-[12px] text-text-3">
          {empty}
        </div>
      </div>
    );
  }

  return (
    <div className={cn("flex flex-col", className)}>
      {toolbar}
      <div
        ref={parentRef}
        className="relative overflow-auto rounded-xl border border-line bg-bg-2"
        style={{ maxHeight }}
      >
        <table
          role="table"
          aria-label={ariaLabel}
          aria-rowcount={rows.length}
          aria-colcount={table.getVisibleLeafColumns().length}
          className="w-full border-collapse text-left text-[12px]"
          style={
            wantResize ? { width: table.getCenterTotalSize() || undefined } : undefined
          }
        >
          <thead className="sticky top-0 z-[1] bg-bg-2 shadow-[0_1px_0_var(--color-line)]">
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>
                {hg.headers.map((header) => {
                  const sort = header.column.getIsSorted();
                  const canSort = header.column.getCanSort();
                  const canResize =
                    wantResize && header.column.getCanResize();
                  const canPin =
                    wantPinning && header.column.getCanPin?.() !== false;
                  const pinned = header.column.getIsPinned?.();
                  const sortIndex = header.column.getSortIndex?.();
                  const sortCount = prefs.sorting.length;
                  const size = header.column.getSize?.();
                  return (
                    <th
                      key={header.id}
                      scope="col"
                      data-pinned={pinned ?? undefined}
                      className={cn(
                        "relative border-b border-line px-3 py-2 text-[10px] font-bold uppercase tracking-[0.12em] text-text-5",
                        canSort && "cursor-pointer select-none hover:text-text-2",
                        pinned === "left" && "sticky left-0 z-[2] bg-bg-2",
                        pinned === "right" && "sticky right-0 z-[2] bg-bg-2",
                      )}
                      style={
                        wantResize && size
                          ? { width: size, minWidth: size }
                          : undefined
                      }
                      aria-sort={
                        sort === "asc"
                          ? "ascending"
                          : sort === "desc"
                            ? "descending"
                            : "none"
                      }
                      onClick={
                        canSort
                          ? header.column.getToggleSortingHandler()
                          : undefined
                      }
                    >
                      <span className="inline-flex w-full items-center gap-1">
                        {flexRender(
                          header.column.columnDef.header,
                          header.getContext(),
                        )}
                        {sort === "asc" && (
                          <span aria-hidden className="text-text-3">
                            {"▲"}
                          </span>
                        )}
                        {sort === "desc" && (
                          <span aria-hidden className="text-text-3">
                            {"▼"}
                          </span>
                        )}
                        {sort && sortCount > 1 && sortIndex !== undefined && (
                          <span
                            aria-hidden
                            className="ml-0.5 rounded bg-bg-3 px-1 text-[9px] text-text-3"
                          >
                            {sortIndex + 1}
                          </span>
                        )}
                        {canPin && (
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              const next =
                                pinned === "left"
                                  ? false
                                  : pinned === "right"
                                    ? "left"
                                    : "right";
                              header.column.pin(next);
                            }}
                            aria-label={
                              pinned
                                ? `Détacher la colonne (${pinned})`
                                : "Épingler la colonne"
                            }
                            title={
                              pinned
                                ? `Pinned ${pinned} — clic pour cycler`
                                : "Épingler"
                            }
                            className="ml-auto text-[10px] text-text-5 hover:text-text-2"
                          >
                            {pinned === "left"
                              ? "⟸"
                              : pinned === "right"
                                ? "⟹"
                                : "⇲"}
                          </button>
                        )}
                      </span>
                      {canResize && (
                        <span
                          role="separator"
                          aria-orientation="vertical"
                          aria-label={`Redimensionner ${header.column.id}`}
                          onMouseDown={header.getResizeHandler()}
                          onTouchStart={header.getResizeHandler()}
                          onClick={(e) => e.stopPropagation()}
                          className={cn(
                            "absolute top-0 right-0 h-full w-1 cursor-col-resize select-none touch-none bg-line/40 hover:bg-text-3",
                            header.column.getIsResizing?.() && "bg-text-2",
                          )}
                        />
                      )}
                    </th>
                  );
                })}
              </tr>
            ))}
          </thead>
          <tbody className="relative">
            {!fallback && renderedItems.length > 0 && (
              <tr aria-hidden style={{ height: renderedItems[0].start }} />
            )}
            {renderedItems.map((vi) => {
              const row = rows[vi.index];
              return (
                <tr
                  key={row.id}
                  aria-rowindex={vi.index + 1}
                  className="border-b border-line/60 hover:bg-bg-3/40"
                  style={{ height: estimatedRowHeight }}
                >
                  {row.getVisibleCells().map((cell) => {
                    const pinned = cell.column.getIsPinned?.();
                    const size = cell.column.getSize?.();
                    return (
                      <td
                        key={cell.id}
                        data-pinned={pinned ?? undefined}
                        className={cn(
                          "px-3 py-1.5 align-middle text-text-2",
                          pinned === "left" && "sticky left-0 z-[1] bg-bg-2",
                          pinned === "right" && "sticky right-0 z-[1] bg-bg-2",
                        )}
                        style={
                          wantResize && size
                            ? { width: size, minWidth: size }
                            : undefined
                        }
                      >
                        {flexRender(
                          cell.column.columnDef.cell,
                          cell.getContext(),
                        )}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
            {!fallback && renderedItems.length > 0 && (
              <tr
                aria-hidden
                style={{
                  height:
                    totalSize - (renderedItems[renderedItems.length - 1].end ?? 0),
                }}
              />
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
