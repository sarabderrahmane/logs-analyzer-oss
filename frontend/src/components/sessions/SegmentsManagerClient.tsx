"use client";

/**
 * Phase 6.1 étape 3 — gestion des segments nommés.
 *
 * Table des segments applicables à la session (portées session/projet/
 * global) : renommage inline, historique des révisions avec rollback
 * (le rollback est un PATCH des params d'une révision → nouvelle
 * version, jamais de réécriture d'historique), suppression en deux
 * clics. La création se fait depuis le picker de session (état filtré
 * → « Enregistrer ce segment… »).
 */

import Link from "next/link";
import { useState } from "react";

import {
  useDeleteSegment,
  usePatchSegment,
  useSegmentRevisions,
  useSegments,
  type NamedSegment,
} from "@/hooks/queries/useSegments";
import { segmentParamSummary } from "@/lib/segments";

interface Props {
  sessionId: string;
}

function RevisionsPanel({
  sessionId,
  segment,
}: {
  sessionId: string;
  segment: NamedSegment;
}) {
  const { data: revisions = [], isLoading } = useSegmentRevisions(segment.id);
  const patch = usePatchSegment(sessionId);

  if (isLoading) {
    return <p className="m-0 text-[12px] italic text-text-4">Chargement…</p>;
  }
  if (revisions.length === 0) {
    return (
      <p className="m-0 text-[12px] text-text-4">
        Aucune révision antérieure — le segment n&apos;a jamais été modifié.
      </p>
    );
  }
  return (
    <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
      {revisions.map((rev) => (
        <li
          key={rev.version}
          className="flex flex-wrap items-center gap-3 rounded border border-line/60 bg-bg px-3 py-1.5 text-[12px]"
        >
          <span className="ui-mono text-text-4">v{rev.version}</span>
          <span className="text-text-2">{rev.name}</span>
          <span className="text-text-3">{segmentParamSummary(rev.params)}</span>
          <span className="ui-mono text-[11px] text-text-5">
            {rev.updated_at}
          </span>
          <button
            type="button"
            disabled={patch.isPending}
            onClick={() =>
              patch.mutate({
                segmentId: segment.id,
                params: rev.params,
              })
            }
            className="ml-auto rounded border border-line px-2 py-0.5 text-[11px] font-semibold text-text-2 hover:border-blue/50 hover:text-blue disabled:opacity-50"
          >
            Restaurer ces paramètres
          </button>
        </li>
      ))}
    </ul>
  );
}

function SegmentRow({
  sessionId,
  segment,
}: {
  sessionId: string;
  segment: NamedSegment;
}) {
  const patch = usePatchSegment(sessionId);
  const remove = useDeleteSegment(sessionId);
  const [renaming, setRenaming] = useState(false);
  const [name, setName] = useState(segment.name);
  const [showRevisions, setShowRevisions] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const submitRename = () => {
    const trimmed = name.trim();
    if (!trimmed || trimmed === segment.name) {
      setRenaming(false);
      setName(segment.name);
      return;
    }
    patch.mutate(
      { segmentId: segment.id, name: trimmed },
      { onSuccess: () => setRenaming(false) },
    );
  };

  return (
    <li className="rounded-xl border border-line bg-bg-2 p-4">
      <div className="flex flex-wrap items-center gap-3">
        {renaming ? (
          <form
            className="flex items-center gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              submitRename();
            }}
          >
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              aria-label={`Nouveau nom pour ${segment.name}`}
              maxLength={120}
              // eslint-disable-next-line jsx-a11y/no-autofocus
              autoFocus
              className="h-8 w-56 rounded-md border border-line bg-bg px-2 text-[13px] text-text outline-none focus:border-cyan"
            />
            <button
              type="submit"
              disabled={patch.isPending}
              className="h-8 rounded border border-blue/50 bg-blue/10 px-2.5 text-[12px] font-semibold text-blue disabled:opacity-50"
            >
              OK
            </button>
          </form>
        ) : (
          <span className="text-[14px] font-semibold text-text">
            {segment.name}
          </span>
        )}
        <span className="rounded border border-line px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-wider text-text-4">
          {segment.scope}
        </span>
        <span className="text-[12px] text-text-3">
          {segmentParamSummary(segment.params)}
        </span>
        <span className="ui-mono text-[11px] text-text-5">
          v{segment.version} · {segment.updated_at}
        </span>
        <span className="ml-auto flex items-center gap-1.5">
          <Link
            href={`/sessions/${sessionId}?segment_id=${encodeURIComponent(segment.id)}`}
            className="rounded border border-line px-2 py-1 text-[11px] font-semibold text-text-2 no-underline hover:border-blue/50 hover:text-blue"
          >
            Appliquer
          </Link>
          <button
            type="button"
            onClick={() => setRenaming((v) => !v)}
            className="rounded border border-line px-2 py-1 text-[11px] font-semibold text-text-2 hover:text-text"
          >
            Renommer
          </button>
          <button
            type="button"
            onClick={() => setShowRevisions((v) => !v)}
            aria-expanded={showRevisions}
            className="rounded border border-line px-2 py-1 text-[11px] font-semibold text-text-2 hover:text-text"
          >
            Révisions
          </button>
          <button
            type="button"
            onClick={() => {
              if (!confirmDelete) {
                setConfirmDelete(true);
                return;
              }
              remove.mutate(segment.id);
            }}
            className="rounded border border-line px-2 py-1 text-[11px] font-semibold text-red hover:border-red-2"
          >
            {confirmDelete ? "Confirmer ?" : "Supprimer"}
          </button>
        </span>
      </div>
      {showRevisions && (
        <div className="mt-3 border-t border-line/60 pt-3">
          <RevisionsPanel sessionId={sessionId} segment={segment} />
        </div>
      )}
    </li>
  );
}

export function SegmentsManagerClient({ sessionId }: Props) {
  const { data: segments = [], isLoading } = useSegments(sessionId);

  if (isLoading) {
    return <p className="text-[12px] italic text-text-3">Chargement…</p>;
  }
  if (segments.length === 0) {
    return (
      <p className="max-w-prose text-[13px] text-text-3">
        Aucun segment nommé pour l&apos;instant. Filtrez une vue de la
        session (section, template, bot…) puis « Enregistrer ce segment… »
        dans la barre de segment pour en créer un.
      </p>
    );
  }
  return (
    <ul className="m-0 flex list-none flex-col gap-3 p-0">
      {segments.map((seg) => (
        <SegmentRow key={seg.id} sessionId={sessionId} segment={seg} />
      ))}
    </ul>
  );
}
