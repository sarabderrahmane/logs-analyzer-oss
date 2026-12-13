"use client";

/**
 * F5-02 / F5-08 — Funnel vertical multi-étages.
 *
 * Chaque étage = barre de largeur proportionnelle au count. Drop-off %
 * affiché entre étages. Click stage = drill (callback).
 *
 * Réutilisable pour :
 * - F5-02 Discovery (5 étages : sitemap → crawled → indexable → 2xx → active)
 * - F5-08 ActiveInactive (3 étages : crawled → 2xx → active)
 */

import { useMemo } from "react";

import { cn } from "@/lib/cn";
import type { FunnelStage } from "@/hooks/queries/useDiscoveryFunnel";
import { stageLabel } from "@/hooks/queries/useDiscoveryFunnel";

export interface DiscoveryFunnelProps {
  stages: FunnelStage[];
  /** Slot d'avertissement si data partielle (sitemap absent, enrich manquant). */
  warning?: string;
  /** Click handler = drill l'étape ciblée (`stage.name`). */
  onStageClick?: (stageName: string) => void;
  /** Couleurs personnalisables (par étage, sinon gradient). */
  colors?: string[];
  rowHeight?: number;
}

// UI-pass 2026-05-04 (audit Agent C) : la palette arc-en-ciel etait un
// anti-pattern (Mixpanel/Amplitude utilisent une seule teinte avec
// saturation decroissante). Ici on fade le bleu primaire de 100% (etape 1)
// a 35% (derniere etape) — la regression visuelle d'une etape a la suivante
// renforce naturellement la lecture du drop-off.
const DEFAULT_PALETTE = [
  "#3B82F6",
  "#3B82F6E0",
  "#3B82F6BB",
  "#3B82F699",
  "#3B82F677",
  "#3B82F659",
];

export function DiscoveryFunnel({
  stages,
  warning,
  onStageClick,
  colors = DEFAULT_PALETTE,
  rowHeight = 44,
}: DiscoveryFunnelProps) {
  const max = useMemo(
    () => Math.max(1, ...stages.map((s) => s.count)),
    [stages],
  );

  if (stages.length === 0) {
    return (
      <div
        role="status"
        className="rounded-md border border-line bg-bg/40 p-6 text-center text-[13px] text-text-3"
      >
        Pas encore de données pour le funnel de découverte.
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-2.5">
      {warning && (
        <div
          role="note"
          className="rounded-md border-l-2 border-amber bg-amber/10 px-3 py-2 text-[12px] text-text-2"
        >
          {warning}
        </div>
      )}

      <ol
        className="flex flex-col gap-1.5"
        aria-label="Funnel de découverte SEO"
      >
        {stages.map((stage, i) => {
          const widthPct = Math.max(8, (stage.count / max) * 100);
          const color = colors[i % colors.length] ?? DEFAULT_PALETTE[0]!;
          const dropoff = stage.dropoff_pct_from_previous;
          const Wrapper = onStageClick ? "button" : "div";
          return (
            <li key={stage.name} className="flex flex-col gap-1">
              <Wrapper
                onClick={
                  onStageClick ? () => onStageClick(stage.name) : undefined
                }
                className={cn(
                  "block w-full text-left",
                  onStageClick &&
                    "cursor-pointer rounded-md hover:ring-1 hover:ring-line-2 focus-visible:ring-1 focus-visible:ring-blue focus-visible:outline-none",
                )}
                aria-label={`Étape ${i + 1} : ${stageLabel(stage.name)} — ${stage.count.toLocaleString("fr-FR")} URLs`}
              >
                <div
                  className="relative overflow-hidden rounded-md"
                  style={{ height: rowHeight }}
                >
                  <div
                    aria-hidden
                    className="absolute inset-0 bg-bg-3"
                  />
                  <div
                    aria-hidden
                    className="absolute inset-y-0 left-0 transition-[width] duration-700 ease-out"
                    style={{
                      width: `${widthPct}%`,
                      background: `linear-gradient(90deg, ${color}, ${color}AA)`,
                      boxShadow: `inset 0 0 0 1px ${color}`,
                    }}
                  />
                  <div className="relative flex h-full items-center justify-between px-3">
                    <span className="text-[12px] font-semibold text-white drop-shadow">
                      {i + 1}. {stageLabel(stage.name)}
                    </span>
                    <span className="font-mono text-[12px] font-bold text-white drop-shadow">
                      {stage.count.toLocaleString("fr-FR")}
                    </span>
                  </div>
                </div>
              </Wrapper>
              {/* UI-pass : suppress -100% bug quand previous=0 (sitemap
                  vide) — affichage trompeur (audit Agent C). */}
              {dropoff !== null &&
                dropoff !== undefined &&
                i > 0 &&
                stages[i - 1] !== undefined &&
                stages[i - 1]!.count > 0 && (
                  <div
                    className="ml-4 flex items-center gap-2 text-[10px] text-text-4"
                    aria-label={`Drop-off ${dropoff.toFixed(1)}% entre étape ${i} et ${i + 1}`}
                  >
                    <span aria-hidden>↓</span>
                    <span
                      className={cn(
                        "font-mono tabular-nums",
                        dropoff > 50
                          ? "text-red"
                          : dropoff > 20
                            ? "text-amber"
                            : "text-text-3",
                      )}
                    >
                      -{dropoff.toFixed(1)}%
                    </span>
                  </div>
                )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
