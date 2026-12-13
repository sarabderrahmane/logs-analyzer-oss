"use client";

/**
 * T-F-22 — Dialog upload CSV pour enrichir une session.
 *
 * Format attendu : CSV avec en-têtes `url_path,page_template,page_indexable,page_canonical_self,page_depth`
 * (toutes optionnelles sauf `url_path`). On parse côté client (chiffres
 * < 50k lignes en pratique pour un sitemap, donc OK même sur main thread).
 */

import { useEffect, useId, useRef, useState } from "react";

import { Button } from "@/components/ui";
import { useEnrichSession } from "@/hooks/mutations/useEnrichSession";

interface ParsedRow {
  url_path: string;
  [k: string]: unknown;
}

function parseCsv(text: string): ParsedRow[] {
  const lines = text.split(/\r?\n/).filter((l) => l.trim().length > 0);
  if (lines.length === 0) return [];
  const headers = lines[0].split(/[,;\t]/).map((h) => h.trim());
  const rows: ParsedRow[] = [];
  for (let i = 1; i < lines.length; i++) {
    const cells = lines[i].split(/[,;\t]/).map((c) => c.trim());
    const row: ParsedRow = { url_path: "" };
    headers.forEach((h, j) => {
      const v = cells[j] ?? "";
      if (h === "page_indexable" || h === "page_canonical_self") {
        row[h] = v.toLowerCase() === "true" || v === "1";
      } else if (h === "page_depth") {
        const n = Number(v);
        if (!Number.isNaN(n)) row[h] = n;
      } else if (h === "url_path") {
        row.url_path = v;
      } else if (h && v) {
        row[h] = v;
      }
    });
    if (row.url_path) rows.push(row);
  }
  return rows;
}

export interface EnrichDialogProps {
  sessionId: string;
  open: boolean;
  onClose: () => void;
}

export function EnrichDialog({ sessionId, open, onClose }: EnrichDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const fileInputId = useId();
  const [file, setFile] = useState<File | null>(null);
  const [parsedCount, setParsedCount] = useState(0);
  const [parseError, setParseError] = useState<string | null>(null);
  const mutation = useEnrichSession(sessionId);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    else if (!open && dialog.open) dialog.close();
  }, [open]);

  useEffect(() => {
    if (!open) {
      setFile(null);
      setParsedCount(0);
      setParseError(null);
      mutation.reset();
    }
  }, [open, mutation]);

  async function onSubmit() {
    if (!file) return;
    setParseError(null);
    try {
      const text = await file.text();
      const pages = parseCsv(text);
      if (pages.length === 0) {
        setParseError("CSV vide ou colonnes manquantes (url_path requis).");
        return;
      }
      setParsedCount(pages.length);
      mutation.mutate(
        { pages },
        {
          onSuccess: () => {
            // Laisser un instant le toast s'afficher avant fermeture
            setTimeout(onClose, 800);
          },
        },
      );
    } catch (err) {
      setParseError(
        err instanceof Error ? err.message : "Lecture du fichier impossible.",
      );
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="rounded-xl border border-line bg-bg-2 p-0 text-text backdrop:bg-black/60"
      onClose={onClose}
      onCancel={onClose}
      aria-labelledby={`${fileInputId}-title`}
    >
      <div className="flex min-w-[420px] max-w-[520px] flex-col gap-4 p-5">
        <header>
          <h2
            id={`${fileInputId}-title`}
            className="m-0 text-[15px] font-bold tracking-tight text-text"
          >
            Enrichir avec une URL list
          </h2>
          <p className="mt-1 text-[12px] text-text-3">
            Upload un CSV (sitemap exporté, crawl Screaming Frog…) pour
            calculer les orphelines et templates. En-têtes attendues :
            <code className="ml-1 rounded-sm bg-bg-3 px-1 py-0.5 font-mono text-[11px]">
              url_path,page_template,page_indexable,page_depth
            </code>
            .
          </p>
        </header>

        <div className="flex flex-col gap-2">
          <label
            htmlFor={fileInputId}
            className="text-[11px] font-semibold uppercase tracking-[0.12em] text-text-5"
          >
            Fichier CSV
          </label>
          <input
            id={fileInputId}
            type="file"
            accept=".csv,text/csv"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="block w-full cursor-pointer rounded-md border border-line bg-bg-3 p-2 text-[12px] text-text-2 file:mr-3 file:rounded-md file:border-0 file:bg-bg-2 file:px-3 file:py-1 file:text-[11px] file:font-semibold file:text-text hover:border-text-5"
          />
          {file && (
            <p className="text-[11px] text-text-3">
              {file.name} ({Math.round(file.size / 1024)} KB)
            </p>
          )}
        </div>

        {parseError && (
          <div
            role="alert"
            className="rounded-md border border-red/40 bg-red/5 p-2 text-[11px] text-red"
          >
            {parseError}
          </div>
        )}
        {mutation.error && (
          <div
            role="alert"
            className="rounded-md border border-red/40 bg-red/5 p-2 text-[11px] text-red"
          >
            {mutation.error.message}
          </div>
        )}
        {mutation.isSuccess && (
          <div
            role="status"
            className="rounded-md border border-emerald/40 bg-emerald/5 p-2 text-[11px] text-emerald"
          >
            {parsedCount} URL{parsedCount > 1 ? "s" : ""} envoyées,{" "}
            {mutation.data?.enriched ?? 0} hits enrichis.
          </div>
        )}

        <footer className="flex justify-end gap-2">
          <Button variant="ghost" size="sm" onClick={onClose} type="button">
            Fermer
          </Button>
          <Button
            variant="primary"
            size="sm"
            type="button"
            disabled={!file || mutation.isPending}
            onClick={onSubmit}
          >
            {mutation.isPending ? "Enrichissement…" : "Enrichir la session"}
          </Button>
        </footer>
      </div>
    </dialog>
  );
}
