"use client";

/**
 * T-F-30 — Menu Saved Views (CRUD).
 *
 * Liste les views (`/sessions/{id}/views`), permet de :
 *   - cliquer une view → restaure le QueryState
 *   - "Sauvegarder cette vue" → ouvre le dialog (SaveViewDialog)
 *   - supprimer (icône poubelle inline)
 *
 * Le QueryState complet est sérialisé dans `params.queryState` côté
 * backend (le champ `params` est `dict[str, Any]`).
 *
 * Notification minimaliste : message inline (pas de toast lib pour
 * limiter le bundle). State `feedback: {kind, message}` éphémère.
 */

import { useState } from "react";

import { Button } from "@/components/ui";
import {
  useSavedViews,
  type SavedView,
} from "@/hooks/queries/useSavedViews";
import { useSaveView } from "@/hooks/mutations/useSaveView";
import { useDeleteView } from "@/hooks/mutations/useDeleteView";
import {
  queryStateToParams,
  type QueryState,
} from "@/lib/queryBuilder/types";
import { savedViewParams, segmentParamSummary } from "@/lib/segments";

import { SaveViewDialog } from "./SaveViewDialog";

export interface SavedViewsMenuProps {
  sessionId: string;
  currentState: QueryState;
  onApply: (state: QueryState) => void;
}

export function SavedViewsMenu({
  sessionId,
  currentState,
  onApply,
}: SavedViewsMenuProps) {
  const { data: views, isLoading } = useSavedViews(sessionId);
  const saveView = useSaveView(sessionId);
  const deleteView = useDeleteView(sessionId);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [feedback, setFeedback] = useState<
    { kind: "success" | "error"; message: string } | null
  >(null);

  const handleSubmit = (data: {
    name: string;
    description: string;
    scope: "session" | "global";
  }) => {
    saveView.mutate(
      {
        name: data.name,
        endpoint: "/sessions/{session_id}/top-urls",
        params: {
          queryState: currentState as unknown as Record<string, unknown>,
          backendParams: queryStateToParams(currentState),
          description: data.description,
          scope: data.scope,
          kind: "segment",
          version: 2,
        },
      },
      {
        onSuccess: () => {
          setDialogOpen(false);
          setFeedback({ kind: "success", message: "Vue sauvegardée." });
          setTimeout(() => setFeedback(null), 3000);
        },
        onError: (e) => {
          setFeedback({
            kind: "error",
            message: e.message || "Échec de la sauvegarde.",
          });
        },
      },
    );
  };

  const handleApply = (view: SavedView) => {
    const vp = savedViewParams(view.params);
    if (vp.queryState) {
      onApply(vp.queryState);
      setFeedback({
        kind: "success",
        message: `Vue « ${view.name} » appliquée.`,
      });
      setTimeout(() => setFeedback(null), 2000);
    }
  };

  const handleDelete = (view: SavedView) => {
    deleteView.mutate(view.id, {
      onSuccess: () => {
        setFeedback({ kind: "success", message: "Vue supprimée." });
        setTimeout(() => setFeedback(null), 2000);
      },
      onError: (e) => {
        setFeedback({
          kind: "error",
          message: e.message || "Échec de la suppression.",
        });
      },
    });
  };

  return (
    <div className="flex flex-col gap-2">
      <details className="group relative">
        <summary
          className="inline-flex h-7 cursor-pointer select-none items-center gap-1 rounded-md border border-line bg-bg-2 px-2 text-[11px] font-medium text-text-3 hover:text-text-2 [&::-webkit-details-marker]:hidden"
          aria-label="Vues sauvegardées"
        >
          Vues sauvegardées
          <span aria-hidden>{"▾"}</span>
        </summary>
        <div
          role="menu"
          aria-label="Vues sauvegardées"
          className="absolute left-0 z-10 mt-1 flex min-w-[280px] flex-col gap-1 rounded-md border border-line bg-bg-2 p-2 shadow-lg"
        >
          <Button
            type="button"
            size="sm"
            variant="subtle"
            onClick={() => setDialogOpen(true)}
            aria-label="Sauvegarder la vue actuelle"
          >
            + Sauvegarder cette vue
          </Button>
          <div className="my-1 h-px bg-line/50" aria-hidden />
          {isLoading && (
            <p className="px-2 py-1 text-[11px] text-text-5">Chargement…</p>
          )}
          {!isLoading && (!views || views.length === 0) && (
            <p className="px-2 py-1 text-[11px] text-text-5">
              Aucune vue sauvegardée.
            </p>
          )}
          {views?.map((v) => {
            const vp = savedViewParams(v.params);
            const summary = segmentParamSummary(vp.backendParams);
            return (
              <div
                key={v.id}
                role="menuitem"
                className="group/item flex items-center gap-2 rounded px-2 py-1 hover:bg-bg-3/40"
              >
                <button
                  type="button"
                  onClick={() => handleApply(v)}
                  className="flex flex-1 flex-col items-start text-left"
                >
                  <span className="text-[12px] font-medium text-text">
                    {v.name}
                  </span>
                  <span className="text-[10px] text-text-5">
                    {summary || vp.scope || "session"}
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => handleDelete(v)}
                  aria-label={`Supprimer la vue ${v.name}`}
                  className="rounded p-1 text-text-5 opacity-0 hover:bg-red/20 hover:text-red group-hover/item:opacity-100 focus:opacity-100"
                >
                  ×
                </button>
              </div>
            );
          })}
        </div>
      </details>

      {feedback && (
        <p
          role="status"
          aria-live="polite"
          className={`text-[11px] ${
            feedback.kind === "success" ? "text-emerald" : "text-red"
          }`}
        >
          {feedback.message}
        </p>
      )}

      <SaveViewDialog
        open={dialogOpen}
        isSubmitting={saveView.isPending}
        onClose={() => setDialogOpen(false)}
        onSubmit={handleSubmit}
      />
    </div>
  );
}
