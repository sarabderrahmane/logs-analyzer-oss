"use client";

/**
 * UI-pass 2026-05-04 — Ajouter un fichier de logs a une session existante.
 *
 * Backend supporte ``POST /api/v1/sessions/{id}/upload?mode=append`` mais
 * aucun lien n'existait dans l'UI (audit Agent B). Implementation minimale :
 * input type=file masque + bouton primaire qui le declenche, upload via
 * fetch streaming, polling du job, refresh de la page a la fin.
 */

import { useRef, useState } from "react";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui";

interface Props {
  sessionId: string;
}

const ACCEPT = ".log,.txt,.gz,.gzip,.json,.ndjson,.zip,.rar";

export function AddFileButton({ sessionId }: Props) {
  const router = useRouter();
  const fileInput = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [jobState, setJobState] = useState<string | null>(null);

  async function handleFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setProgress(0);
    setUploading(true);
    setJobState("upload…");
    try {
      // 1. Upload via XHR pour avoir la progress.
      const accepted = await new Promise<{ job_id: string }>((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open(
          "POST",
          `/api/v1/sessions/${encodeURIComponent(sessionId)}/upload?mode=append`,
        );
        xhr.upload.onprogress = (ev) => {
          if (ev.lengthComputable) {
            setProgress(Math.round((ev.loaded / ev.total) * 100));
          }
        };
        xhr.onload = () => {
          if (xhr.status >= 200 && xhr.status < 300) {
            try {
              resolve(JSON.parse(xhr.responseText));
            } catch (err) {
              reject(err);
            }
          } else {
            reject(new Error(`${xhr.status} ${xhr.responseText.slice(0, 200)}`));
          }
        };
        xhr.onerror = () => reject(new Error("network error"));
        const fd = new FormData();
        fd.append("file", file);
        xhr.send(fd);
      });
      // 2. Poll le job jusqu'a done|failed.
      setJobState("ingest…");
      const start = Date.now();
      while (Date.now() - start < 600_000) {
        const res = await fetch(`/api/v1/jobs/${accepted.job_id}`, {
          cache: "no-store",
        });
        if (!res.ok) throw new Error(`poll ${res.status}`);
        const job = (await res.json()) as { state: string; error?: string };
        if (job.state === "done") {
          setJobState("done");
          router.refresh();
          break;
        }
        if (job.state === "failed") {
          throw new Error(job.error ?? "ingest failed");
        }
        await new Promise((r) => setTimeout(r, 1500));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  return (
    <div className="flex flex-col items-end gap-1">
      <input
        ref={fileInput}
        type="file"
        accept={ACCEPT}
        className="hidden"
        onChange={handleFile}
        disabled={uploading}
      />
      <Button
        variant="primary"
        size="sm"
        type="button"
        onClick={() => fileInput.current?.click()}
        disabled={uploading}
        title="Ajouter un fichier de logs a cette session (mode=append)"
      >
        {uploading
          ? jobState === "upload…"
            ? `Upload ${progress}%`
            : jobState ?? "…"
          : "+ Fichier de logs"}
      </Button>
      {error && (
        <p className="font-mono text-[10px] text-red" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
