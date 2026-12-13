"use client";

/**
 * T-F-26 — Workbench layout 3 panneaux resizables (style Botify Explore).
 *
 *   ┌────────────┬────────────────────────────────────┐
 *   │            │                                    │
 *   │  filters   │            results                 │
 *   │            │                                    │
 *   │            ├────────────────────────────────────┤
 *   │            │           aggregations             │
 *   └────────────┴────────────────────────────────────┘
 *
 * Persistance des ratios via `autoSaveId` (localStorage natif de
 * react-resizable-panels) — l'utilisateur retrouve ses proportions
 * entre sessions.
 *
 * Mobile (≤ md) : on stack verticalement les 3 zones, sans handle
 * resizable (gain UX > gain de configurabilité sur petit écran).
 */

import {
  Panel,
  PanelGroup,
  PanelResizeHandle,
  type PanelGroupProps,
} from "react-resizable-panels";
import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

export interface ExploreLayoutProps {
  /** Panneau gauche (QueryBuilder, presets, saved views). */
  filters: ReactNode;
  /** Panneau central haut (table résultats virtualisée). */
  results: ReactNode;
  /** Panneau central bas (aggregations live). */
  aggregations: ReactNode;
  /** ID utilisé pour persister les ratios en localStorage. */
  autoSaveId?: string;
  /** Classe CSS additionnelle sur le wrapper. */
  className?: string;
}

const HORIZONTAL_PROPS: Pick<PanelGroupProps, "direction"> = {
  direction: "horizontal",
};
const VERTICAL_PROPS: Pick<PanelGroupProps, "direction"> = {
  direction: "vertical",
};

/**
 * Handle de redimensionnement stylé (1 px de séparation, 4 px de hit zone)
 * cohérent avec la palette du design system.
 */
function ResizeHandle({
  orientation,
  ariaLabel,
}: {
  orientation: "vertical" | "horizontal";
  ariaLabel: string;
}) {
  // orientation = barre verticale ou horizontale (visuel).
  const isVertical = orientation === "vertical";
  return (
    <PanelResizeHandle
      aria-label={ariaLabel}
      className={cn(
        "group relative bg-line transition-colors",
        "data-[resize-handle-state=hover]:bg-blue/60",
        "data-[resize-handle-state=drag]:bg-blue",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue",
        isVertical ? "w-px hover:w-[3px]" : "h-px hover:h-[3px]",
      )}
    >
      <span
        aria-hidden
        className={cn(
          "absolute",
          isVertical
            ? "inset-y-0 left-1/2 w-2 -translate-x-1/2"
            : "inset-x-0 top-1/2 h-2 -translate-y-1/2",
        )}
      />
    </PanelResizeHandle>
  );
}

export function ExploreLayout({
  filters,
  results,
  aggregations,
  autoSaveId = "explore-workbench",
  className,
}: ExploreLayoutProps) {
  return (
    <div
      className={cn(
        "flex flex-col gap-4",
        "md:h-[calc(100vh-7rem)] md:gap-0",
        className,
      )}
      data-testid="explore-layout"
    >
      {/* Mobile : stack vertical simple */}
      <div className="flex flex-col gap-4 md:hidden">
        <section
          aria-label="Filtres"
          className="rounded-xl border border-line bg-bg-2 p-3"
        >
          {filters}
        </section>
        <section
          aria-label="Résultats"
          className="rounded-xl border border-line bg-bg-2 p-3"
        >
          {results}
        </section>
        <section
          aria-label="Agrégations"
          className="rounded-xl border border-line bg-bg-2 p-3"
        >
          {aggregations}
        </section>
      </div>

      {/* Desktop : 3 panneaux resizables */}
      <PanelGroup
        {...HORIZONTAL_PROPS}
        autoSaveId={`${autoSaveId}-h`}
        className="hidden h-full md:flex"
      >
        <Panel
          id="filters"
          order={1}
          defaultSize={28}
          minSize={18}
          maxSize={50}
          className="overflow-auto rounded-l-xl border border-line bg-bg-2"
        >
          <div
            aria-label="Filtres"
            role="region"
            className="h-full overflow-auto p-3"
          >
            {filters}
          </div>
        </Panel>

        <ResizeHandle
          orientation="vertical"
          ariaLabel="Redimensionner le panneau de filtres"
        />

        <Panel id="main" order={2} defaultSize={72} minSize={40}>
          <PanelGroup
            {...VERTICAL_PROPS}
            autoSaveId={`${autoSaveId}-v`}
            className="h-full"
          >
            <Panel
              id="results"
              order={1}
              defaultSize={65}
              minSize={30}
              className="overflow-auto rounded-tr-xl border border-l-0 border-line bg-bg-2"
            >
              <div
                aria-label="Résultats"
                role="region"
                className="h-full overflow-auto p-3"
              >
                {results}
              </div>
            </Panel>

            <ResizeHandle
              orientation="horizontal"
              ariaLabel="Redimensionner le panneau de résultats"
            />

            <Panel
              id="aggregations"
              order={2}
              defaultSize={35}
              minSize={15}
              className="overflow-auto rounded-br-xl border border-l-0 border-t-0 border-line bg-bg-2"
            >
              <div
                aria-label="Agrégations"
                role="region"
                className="h-full overflow-auto p-3"
              >
                {aggregations}
              </div>
            </Panel>
          </PanelGroup>
        </Panel>
      </PanelGroup>
    </div>
  );
}
