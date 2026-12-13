"use client";

/**
 * Sélecteur de segment d'une session.
 *
 * Phase 6.1 étape 1 — les segments nommés (entité backend, portée
 * session/projet/globale) remplacent progressivement la convention
 * « session_views avec params de segment ». Le picker liste les deux :
 * les vues héritées restent applicables, les nouveaux segments se
 * créent via « Enregistrer ce segment ». L'état appliqué vit dans
 * l'URL (query params), inchangé.
 */

import { useMemo, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { useSavedViews } from "@/hooks/queries/useSavedViews";
import {
  useCreateSegment,
  useDeleteSegment,
  useSegments,
  type SegmentScope,
} from "@/hooks/queries/useSegments";
import { useUrlMetrics } from "@/hooks/queries/useUrlMetrics";
import {
  hasSegmentParams,
  savedViewParams,
  segmentParamSummary,
  segmentParamsFromSearch,
  segmentParamsToSearchParams,
  segmentScopeParams,
  type SegmentBackendParams,
} from "@/lib/segments";

interface Props {
  sessionId: string;
}

const SCOPE_LABEL: Record<SegmentScope, string> = {
  session: "session",
  project: "projet",
  global: "global",
};

export function SessionSegmentPicker({ sessionId }: Props) {
  const router = useRouter();
  const pathname = usePathname() ?? `/sessions/${sessionId}`;
  const searchParams = useSearchParams();
  const [shouldLoad, setShouldLoad] = useState(() =>
    Boolean(searchParams.get("segment_view") || searchParams.get("segment_id")),
  );
  const { data: views = [] } = useSavedViews(sessionId, {
    enabled: shouldLoad,
  });
  const {
    data: segments = [],
    isFetched: segmentsFetched,
    isLoading,
  } = useSegments(sessionId, { enabled: shouldLoad });
  const createSegment = useCreateSegment(sessionId);
  const deleteSegment = useDeleteSegment(sessionId);

  const [saveOpen, setSaveOpen] = useState(false);
  const [saveName, setSaveName] = useState("");
  const [saveScope, setSaveScope] = useState<SegmentScope>("session");
  const [confirmDelete, setConfirmDelete] = useState(false);

  // Phase 6.2 étape 2 — filtre par métrique externe. Chargement
  // paresseux (même déclencheur que les segments), contrôle affiché
  // seulement si la session a des métriques importées.
  const { data: urlMetrics = [] } = useUrlMetrics(sessionId, {
    enabled: shouldLoad,
  });
  const [metricOpen, setMetricOpen] = useState(false);
  const [metricName, setMetricName] = useState("");
  const [metricOp, setMetricOp] = useState(">=");
  const [metricValue, setMetricValue] = useState("");
  const selectedMetric = urlMetrics.find((m) => m.metric === metricName);
  const metricOps =
    selectedMetric?.kind === "text"
      ? ["=", "!=", "~"]
      : [">=", "<=", ">", "<", "=", "!="];

  const activeParams = useMemo(
    () => segmentParamsFromSearch(Object.fromEntries(searchParams.entries())),
    [searchParams],
  );
  const legacyViews = views.filter((view) =>
    hasSegmentParams(savedViewParams(view.params).backendParams),
  );
  // Phase 6.1 étape 3 — un segment nommé s'applique par référence pure
  // (?segment_id=) : le backend le résout à chaque requête, l'UI suit
  // donc un segment « vivant ». Les vues héritées restent matérialisées.
  const activeSegmentId = searchParams.get("segment_id");
  const activeSegment = activeSegmentId
    ? segments.find((s) => s.id === activeSegmentId)
    : undefined;
  const manualSummary = segmentParamSummary(activeParams);
  const activeSummary = activeSegmentId
    ? activeSegment
      ? `${activeSegment.name} — ${segmentParamSummary(activeSegment.params)}`
      : "Segment nommé appliqué"
    : manualSummary;
  const selectValue = activeSegmentId
    ? `seg:${activeSegmentId}`
    : searchParams.get("segment_view")
      ? `view:${searchParams.get("segment_view")}`
      : "";

  const applyNamedSegment = (segmentId: string) => {
    router.push(`${pathname}?segment_id=${encodeURIComponent(segmentId)}`);
  };

  const pushMaterialized = (params: SegmentBackendParams, viewId: string) => {
    const qs = segmentParamsToSearchParams(params);
    qs.set("segment_view", viewId);
    router.push(`${pathname}?${qs.toString()}`);
  };

  const applySelection = (value: string) => {
    setConfirmDelete(false);
    if (value.startsWith("seg:")) {
      applyNamedSegment(value.slice(4));
      return;
    }
    if (value.startsWith("view:")) {
      const view = legacyViews.find((v) => `view:${v.id}` === value);
      if (view) {
        pushMaterialized(savedViewParams(view.params).backendParams, view.id);
      }
    }
  };

  const clearSegment = () => {
    setConfirmDelete(false);
    router.push(pathname);
  };

  const submitSave = () => {
    const name = saveName.trim();
    // Seules les clés de périmètre se persistent (pas sort/pagination).
    const scoped = segmentScopeParams(activeParams);
    if (!name || !hasSegmentParams(scoped)) return;
    createSegment.mutate(
      { name, scope: saveScope, params: scoped },
      {
        onSuccess: (seg) => {
          setSaveOpen(false);
          setSaveName("");
          applyNamedSegment(seg.id);
        },
      },
    );
  };

  const removeActiveSegment = () => {
    if (!activeSegmentId) return;
    if (!confirmDelete) {
      setConfirmDelete(true);
      return;
    }
    deleteSegment.mutate(activeSegmentId, { onSuccess: clearSegment });
  };

  const applyMetricFilter = () => {
    const value = metricValue.trim();
    if (!metricName || !value) return;
    const qs = segmentParamsToSearchParams({
      ...activeParams,
      metric_filter: `${metricName}${metricOp}${value}`,
    });
    qs.delete("segment_id");
    setMetricOpen(false);
    router.push(`${pathname}?${qs.toString()}`);
  };

  return (
    <div className="border-b border-line bg-bg px-8 py-3">
      <div className="flex flex-col gap-2 md:flex-row md:items-center md:justify-between">
        <div>
          <div className="text-[10px] font-bold uppercase tracking-[0.14em] text-text-5">
            Segment applique
          </div>
          <div className="mt-0.5 text-[12px] text-text-3">
            {activeSummary || "Vue globale de la session"}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            className="h-8 min-w-[220px] rounded-md border border-line bg-bg-2 px-2 text-[12px] text-text outline-none focus:border-cyan"
            value={selectValue}
            onFocus={() => setShouldLoad(true)}
            onMouseEnter={() => setShouldLoad(true)}
            onChange={(event) => {
              const value = event.target.value;
              if (value) applySelection(value);
              else clearSegment();
            }}
            disabled={
              isLoading ||
              (segmentsFetched &&
                segments.length === 0 &&
                legacyViews.length === 0)
            }
            aria-label="Segment sauvegarde"
          >
            <option value="">Session complete</option>
            {segments.length > 0 && (
              <optgroup label="Segments nommes">
                {segments.map((seg) => (
                  <option key={seg.id} value={`seg:${seg.id}`}>
                    {seg.name} · {SCOPE_LABEL[seg.scope]} ·{" "}
                    {segmentParamSummary(seg.params)}
                  </option>
                ))}
              </optgroup>
            )}
            {legacyViews.length > 0 && (
              <optgroup label="Vues heritees">
                {legacyViews.map((view) => {
                  const params = savedViewParams(view.params).backendParams;
                  return (
                    <option key={view.id} value={`view:${view.id}`}>
                      {view.name} - {segmentParamSummary(params)}
                    </option>
                  );
                })}
              </optgroup>
            )}
          </select>
          {urlMetrics.length > 0 && !activeSegmentId && (
            <button
              type="button"
              onClick={() => setMetricOpen((v) => !v)}
              aria-expanded={metricOpen}
              className="h-8 rounded-md border border-line bg-bg-2 px-3 text-[12px] font-semibold text-text-2 hover:text-text"
            >
              + Métrique
            </button>
          )}
          {manualSummary && !activeSegmentId && (
            <button
              type="button"
              onClick={() => {
                setShouldLoad(true);
                setSaveOpen((v) => !v);
              }}
              className="h-8 rounded-md border border-line bg-bg-2 px-3 text-[12px] font-semibold text-text-2 hover:text-text"
            >
              Enregistrer ce segment…
            </button>
          )}
          {activeSegmentId && (
            <button
              type="button"
              onClick={removeActiveSegment}
              className="h-8 rounded-md border border-line bg-bg-2 px-3 text-[12px] font-semibold text-red hover:border-red-2"
            >
              {confirmDelete ? "Confirmer la suppression ?" : "Supprimer"}
            </button>
          )}
          {activeSummary && (
            <button
              type="button"
              onClick={clearSegment}
              className="h-8 rounded-md border border-line bg-bg-2 px-3 text-[12px] font-semibold text-text-2 hover:text-text"
            >
              Réinitialiser
            </button>
          )}
        </div>
      </div>

      {metricOpen && !activeSegmentId && (
        <form
          className="mt-3 flex flex-wrap items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            applyMetricFilter();
          }}
        >
          <select
            value={metricName}
            onChange={(e) => {
              const name = e.target.value;
              setMetricName(name);
              const kind = urlMetrics.find((m) => m.metric === name)?.kind;
              setMetricOp(kind === "text" ? "=" : ">=");
            }}
            aria-label="Métrique externe"
            className="h-8 rounded-md border border-line bg-bg-2 px-2 text-[12px] text-text outline-none focus:border-cyan"
          >
            <option value="">Choisir une métrique…</option>
            {urlMetrics.map((m) => (
              <option key={m.metric} value={m.metric}>
                {m.metric} ({m.kind === "number" ? "num" : "texte"})
              </option>
            ))}
          </select>
          <select
            value={metricOp}
            onChange={(e) => setMetricOp(e.target.value)}
            aria-label="Opérateur"
            className="h-8 rounded-md border border-line bg-bg-2 px-2 font-mono text-[12px] text-text outline-none focus:border-cyan"
          >
            {metricOps.map((op) => (
              <option key={op} value={op}>
                {op === "~" ? "contient" : op}
              </option>
            ))}
          </select>
          <input
            type="text"
            value={metricValue}
            onChange={(e) => setMetricValue(e.target.value)}
            placeholder={selectedMetric?.kind === "text" ? "valeur" : "ex : 50"}
            aria-label="Valeur du filtre métrique"
            maxLength={200}
            className="h-8 w-36 rounded-md border border-line bg-bg-2 px-2 text-[12px] text-text outline-none focus:border-cyan"
          />
          <button
            type="submit"
            disabled={!metricName || !metricValue.trim()}
            className="h-8 rounded-md border border-blue/50 bg-blue/10 px-3 text-[12px] font-semibold text-blue hover:bg-blue/20 disabled:opacity-50"
          >
            Appliquer
          </button>
        </form>
      )}

      {saveOpen && manualSummary && !activeSegmentId && (
        <form
          className="mt-3 flex flex-wrap items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            submitSave();
          }}
        >
          <input
            type="text"
            value={saveName}
            onChange={(e) => setSaveName(e.target.value)}
            placeholder="Nom du segment (ex : Pages produit)"
            aria-label="Nom du segment"
            maxLength={120}
            className="h-8 w-64 rounded-md border border-line bg-bg-2 px-2 text-[12px] text-text outline-none focus:border-cyan"
          />
          <select
            value={saveScope}
            onChange={(e) => setSaveScope(e.target.value as SegmentScope)}
            aria-label="Portee du segment"
            className="h-8 rounded-md border border-line bg-bg-2 px-2 text-[12px] text-text outline-none focus:border-cyan"
          >
            <option value="session">Cette session</option>
            <option value="project">Tout le projet</option>
            <option value="global">Global</option>
          </select>
          <button
            type="submit"
            disabled={!saveName.trim() || createSegment.isPending}
            className="h-8 rounded-md border border-blue/50 bg-blue/10 px-3 text-[12px] font-semibold text-blue hover:bg-blue/20 disabled:opacity-50"
          >
            {createSegment.isPending ? "Enregistrement…" : "Enregistrer"}
          </button>
          {createSegment.isError && (
            <span role="alert" className="text-[11px] text-red">
              Échec de l&apos;enregistrement — vérifiez le nom et vos droits.
            </span>
          )}
        </form>
      )}
    </div>
  );
}
