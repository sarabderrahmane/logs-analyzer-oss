"use client";

/**
 * F5-10 — Editeur de tableau de bord drag-and-drop.
 *
 * Layout persisté dans localStorage par session
 * (`logs-analyzer/dashboard/{sessionId}`). User pioche ses widgets dans la
 * `WidgetLibrary`, les réorganise via @dnd-kit/sortable. Bouton "Réinitialiser"
 * recharge le layout par défaut (4 KPI + 4 charts).
 */

import { useCallback, useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui";
import { defaultLayout } from "@/lib/dashboard/widgets";
import {
  loadDashboard,
  newInstanceId,
  saveDashboard,
  type WidgetInstance,
} from "@/lib/dashboard/persistence";

import { SaveToServerPanel } from "./SaveToServerPanel";
import { WidgetGrid } from "./WidgetGrid";
import { WidgetLibrary } from "./WidgetLibrary";

interface DashboardComposerProps {
  sessionId: string;
}

function buildDefaultInstances(): WidgetInstance[] {
  return defaultLayout().map((widgetId) => ({
    instanceId: newInstanceId(),
    widgetId,
  }));
}

export function DashboardComposer({ sessionId }: DashboardComposerProps) {
  const [widgets, setWidgets] = useState<WidgetInstance[]>([]);
  const [hydrated, setHydrated] = useState(false);
  const [libraryOpen, setLibraryOpen] = useState(false);
  const [savedAt, setSavedAt] = useState<string | null>(null);

  // Hydratation depuis localStorage côté client uniquement.
  useEffect(() => {
    const stored = loadDashboard(sessionId);
    if (stored && stored.widgets.length > 0) {
      setWidgets(stored.widgets);
      setSavedAt(stored.updatedAt);
    } else {
      setWidgets(buildDefaultInstances());
    }
    setHydrated(true);
  }, [sessionId]);

  // Auto-save sur tout changement.
  useEffect(() => {
    if (!hydrated) return;
    const layout = saveDashboard(sessionId, widgets);
    setSavedAt(layout.updatedAt);
  }, [hydrated, sessionId, widgets]);

  const usedIds = useMemo(() => widgets.map((w) => w.widgetId), [widgets]);

  const handleAdd = useCallback((widgetId: string) => {
    setWidgets((prev) => [
      ...prev,
      { instanceId: newInstanceId(), widgetId },
    ]);
  }, []);

  const handleReset = useCallback(() => {
    setWidgets(buildDefaultInstances());
  }, []);

  const handleClear = useCallback(() => {
    setWidgets([]);
  }, []);

  if (!hydrated) {
    return null;
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-[12px] text-text-3">
          <span>{widgets.length} widget(s)</span>
          {savedAt && (
            <span aria-live="polite">
              · sauvegardé{" "}
              <time dateTime={savedAt}>
                {new Date(savedAt).toLocaleTimeString("fr-FR")}
              </time>
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="subtle"
            size="sm"
            onClick={handleClear}
            disabled={widgets.length === 0}
          >
            Tout retirer
          </Button>
          <Button variant="subtle" size="sm" onClick={handleReset}>
            Layout par défaut
          </Button>
          <Button
            variant="primary"
            size="sm"
            onClick={() => setLibraryOpen(true)}
          >
            + Ajouter un widget
          </Button>
        </div>
      </div>

      <WidgetGrid
        sessionId={sessionId}
        widgets={widgets}
        onChange={setWidgets}
      />

      <WidgetLibrary
        open={libraryOpen}
        onClose={() => setLibraryOpen(false)}
        onAdd={handleAdd}
        alreadyUsedIds={usedIds}
      />

      <SaveToServerPanel
        sessionId={sessionId}
        layout={{ widgets, version: 1 }}
      />
    </div>
  );
}
