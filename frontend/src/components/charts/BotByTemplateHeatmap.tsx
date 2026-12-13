"use client";

/**
 * F5-06 — Heatmap matricielle (bot family rows × template cols).
 *
 * Permet de voir d'un coup d'œil "GPTBot adore /blog mais ignore /produit",
 * ou "ClaudeBot ne crawl que les pages d'accueil templates", etc.
 *
 * Couleur intensité = log(hits) pour bien distinguer les petits volumes.
 */

import { useMemo, useState } from "react";

import { botColor } from "@/lib/charts/colors";
import { cn } from "@/lib/cn";

export interface BotByTemplateHeatmapProps {
  rows: { bot_family: string }[];
  cols: { template: string }[];
  cells: { row_idx: number; col_idx: number; hits: number }[];
  cellSize?: number;
  onCellClick?: (botFamily: string, template: string, hits: number) => void;
}

interface HoverCell {
  rowIdx: number;
  colIdx: number;
  hits: number;
}

export function BotByTemplateHeatmap({
  rows,
  cols,
  cells,
  cellSize = 28,
  onCellClick,
}: BotByTemplateHeatmapProps) {
  const [hover, setHover] = useState<HoverCell | null>(null);

  const { lookup, max } = useMemo(() => {
    const m = new Map<string, number>();
    let mx = 0;
    for (const c of cells) {
      m.set(`${c.row_idx}|${c.col_idx}`, c.hits);
      if (c.hits > mx) mx = c.hits;
    }
    return { lookup: m, max: mx };
  }, [cells]);

  if (rows.length === 0 || cols.length === 0) {
    return (
      <div
        role="status"
        className="rounded-md border border-line bg-bg/40 p-6 text-center text-[13px] text-text-3"
      >
        Pas encore de données pour la matrice bot × template.
      </div>
    );
  }

  function intensity(hits: number): number {
    if (hits <= 0 || max <= 0) return 0;
    return 0.15 + 0.85 * Math.sqrt(hits / max);
  }

  const labelColWidth = 120;

  return (
    <div className="flex flex-col gap-3">
      <div className="overflow-x-auto">
        <table
          className="border-collapse"
          aria-label="Matrice bot family × template"
        >
          <caption className="sr-only">
            Heatmap : couleur de chaque cellule = volume de hits du bot
            (ligne) sur le template (colonne).
          </caption>
          <thead>
            <tr>
              <th
                style={{ width: labelColWidth, minWidth: labelColWidth }}
                className="sticky left-0 z-10 bg-bg-2 text-[10px] font-bold uppercase tracking-[0.14em] text-text-5"
              >
                Bot \ Template
              </th>
              {cols.map((col) => (
                <th
                  key={col.template}
                  scope="col"
                  className="px-1 py-1 font-mono text-[10px] font-semibold text-text-3"
                  style={{
                    width: cellSize,
                    minWidth: cellSize,
                  }}
                >
                  <div
                    className="origin-bottom-left -rotate-45 truncate text-left"
                    style={{ width: 80 }}
                    title={col.template}
                  >
                    {col.template}
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, rowIdx) => {
              const color = botColor(row.bot_family, rowIdx);
              return (
                <tr key={row.bot_family}>
                  <th
                    scope="row"
                    style={{ width: labelColWidth, minWidth: labelColWidth }}
                    className="sticky left-0 z-10 bg-bg-2 px-2 py-0.5 text-left font-mono text-[11px] text-text-2"
                  >
                    <span
                      aria-hidden
                      className="mr-1.5 inline-block h-2 w-2 rounded-full"
                      style={{ background: color }}
                    />
                    {row.bot_family}
                  </th>
                  {cols.map((col, colIdx) => {
                    const hits =
                      lookup.get(`${rowIdx}|${colIdx}`) ?? 0;
                    const alpha = intensity(hits);
                    const isHover =
                      hover?.rowIdx === rowIdx &&
                      hover.colIdx === colIdx;
                    return (
                      <td
                        key={`${rowIdx}|${colIdx}`}
                        style={{
                          width: cellSize,
                          height: cellSize,
                          background:
                            hits > 0
                              ? `${color}${Math.round(alpha * 255)
                                  .toString(16)
                                  .padStart(2, "0")}`
                              : "transparent",
                          boxShadow: isHover
                            ? `inset 0 0 0 1.5px ${color}`
                            : undefined,
                        }}
                        className={cn(
                          "border border-bg-3/50",
                          hits > 0 && onCellClick && "cursor-pointer",
                        )}
                        onMouseEnter={() =>
                          setHover({ rowIdx, colIdx, hits })
                        }
                        onMouseLeave={() => setHover(null)}
                        onClick={() => {
                          if (hits > 0 && onCellClick) {
                            onCellClick(row.bot_family, col.template, hits);
                          }
                        }}
                        title={`${row.bot_family} · ${col.template} · ${hits.toLocaleString("fr-FR")} hits`}
                      >
                        <span className="sr-only">
                          {row.bot_family} {col.template}: {hits} hits
                        </span>
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {hover && (
        <div
          aria-live="polite"
          className="rounded-md border border-line bg-bg-3 px-3 py-2 text-[12px]"
        >
          <span className="font-mono text-text-3">
            {rows[hover.rowIdx]?.bot_family}
          </span>{" "}
          ·{" "}
          <span className="font-bold text-white">
            {cols[hover.colIdx]?.template}
          </span>{" "}
          :{" "}
          <span className="font-mono font-bold text-text">
            {hover.hits.toLocaleString("fr-FR")} hits
          </span>
        </div>
      )}
    </div>
  );
}
