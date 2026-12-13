"use client";

/**
 * T-F-22 — Actions header pour la page détail session :
 * dialogs Enrichir CSV / Supprimer.
 *
 * UX-pass 2026-05-04 (audits Agent A + B) :
 *  - Hierarchie CTA repensée : "+ Fichier de logs" devient l'action
 *    primaire (combler la lacune Agent B : on ne pouvait pas ajouter un
 *    fichier a une session existante).
 *  - "Enrichir CSV" + "Export .md" restent en ghost.
 *  - "Supprimer" sort du flux principal vers un menu overflow ⋯ pour ne
 *    plus dominer visuellement (audit A : "Supprimer" rouge filled
 *    ressemblait a l'action primaire).
 *
 * T-F-25 — Les dialogs sont en `dynamic()` (pas SSR) puisqu'ils ne sont
 * jamais rendus avant un click utilisateur.
 */

import dynamic from "next/dynamic";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui";
import {
  segmentParamsFromSearch,
  segmentParamsToSearchParams,
} from "@/lib/segments";
import { AddFileButton } from "./AddFileButton";

const DeleteSessionDialog = dynamic(
  () => import("./DeleteSessionDialog").then((m) => m.DeleteSessionDialog),
  { ssr: false },
);
const EnrichDialog = dynamic(
  () => import("./EnrichDialog").then((m) => m.EnrichDialog),
  { ssr: false },
);

export interface SessionActionsProps {
  sessionId: string;
  sessionLabel: string;
}

export function SessionActions({
  sessionId,
  sessionLabel,
}: SessionActionsProps) {
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [enrichOpen, setEnrichOpen] = useState(false);
  const searchParams = useSearchParams();
  const reportParams = segmentParamsToSearchParams(
    segmentParamsFromSearch(Object.fromEntries(searchParams.entries())),
  );
  reportParams.set("download", "1");
  const reportHref = `/api/v1/sessions/${sessionId}/report?${reportParams.toString()}`;

  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <AddFileButton sessionId={sessionId} />
        <Button
          variant="ghost"
          size="sm"
          type="button"
          onClick={() => setEnrichOpen(true)}
        >
          Enrichir CSV
        </Button>
        <Button asChild variant="ghost" size="sm">
          <a
            href={reportHref}
            download
            title="Rapport audit Markdown — peut être converti en PDF avec pandoc"
          >
            Export .md
          </a>
        </Button>
        <OverflowMenu onDelete={() => setDeleteOpen(true)} />
      </div>

      {deleteOpen && (
        <DeleteSessionDialog
          sessionId={sessionId}
          sessionLabel={sessionLabel}
          open={deleteOpen}
          onClose={() => setDeleteOpen(false)}
        />
      )}
      {enrichOpen && (
        <EnrichDialog
          sessionId={sessionId}
          open={enrichOpen}
          onClose={() => setEnrichOpen(false)}
        />
      )}
    </>
  );
}

function OverflowMenu({ onDelete }: { onDelete: () => void }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);
  return (
    <div ref={ref} className="relative">
      <Button
        variant="ghost"
        size="sm"
        type="button"
        aria-label="Plus d'actions"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        ⋯
      </Button>
      {open && (
        <div
          role="menu"
          className="absolute right-0 top-[calc(100%+4px)] z-30 min-w-[200px] rounded-md border border-line bg-bg-2 py-1 shadow-lg"
        >
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setOpen(false);
              onDelete();
            }}
            className="block w-full px-3 py-2 text-left text-[13px] text-red transition-colors hover:bg-red/10 focus:bg-red/10 focus:outline-none"
          >
            Supprimer la session
          </button>
        </div>
      )}
    </div>
  );
}
