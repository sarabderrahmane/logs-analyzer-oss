"use client";

/**
 * T-F-53 — Page SQL Explorer.
 *
 * - Éditeur SQL (textarea Phase 4 ; Monaco prévu en upgrade ultérieur)
 * - SnippetsMenu : 12 templates SEO fréquents
 * - History (20 dernières en localStorage)
 * - Submit POST /sessions/{id}/sql
 * - Results en table HTML simple (pas de DataTable virtualisée pour
 *   préserver le bundle ; results limités côté backend max_rows=1000)
 * - 403 → message "SQL console désactivée par les Settings".
 */
import { useCallback, useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui";
import { QueryHistory } from "./QueryHistory";
import { SnippetsMenu } from "./SnippetsMenu";
import { SqlEditor } from "./SqlEditor";
import {
  useExecuteSql,
  type SqlError,
  type SqlResult,
} from "@/hooks/mutations/useExecuteSql";

interface Props {
  sessionId: string;
}

const HISTORY_KEY_PREFIX = "logs-analyzer.sql-history.";
const HISTORY_MAX = 20;
const DEFAULT_SQL = "SELECT * FROM hits LIMIT 10;";

function loadHistory(sessionId: string): string[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(HISTORY_KEY_PREFIX + sessionId);
    if (!raw) return [];
    const arr = JSON.parse(raw);
    return Array.isArray(arr) ? arr.slice(0, HISTORY_MAX) : [];
  } catch {
    return [];
  }
}

function saveHistory(sessionId: string, history: string[]): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(
      HISTORY_KEY_PREFIX + sessionId,
      JSON.stringify(history.slice(0, HISTORY_MAX)),
    );
  } catch {
    // ignore quota errors
  }
}

function ResultsView({ result }: { result: SqlResult }) {
  if (result.row_count === 0) {
    return (
      <p className="text-[13px] text-text-3">
        0 ligne — exécuté en {result.elapsed_ms} ms.
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-2">
      <p className="text-[11px] text-text-4">
        {result.row_count.toLocaleString("fr-FR")} ligne(s) — {result.elapsed_ms} ms
      </p>
      <div className="max-h-[480px] overflow-auto rounded-md border border-line bg-bg-2">
        <table className="w-full text-[11px]">
          <thead className="sticky top-0 bg-bg-3">
            <tr className="border-b border-line">
              {result.columns.map((c) => (
                <th
                  key={c}
                  className="px-2 py-1.5 text-left font-mono font-bold text-text"
                >
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {result.rows.map((row, i) => (
              <tr key={i} className="border-b border-line/40">
                {row.map((cell, j) => (
                  <td
                    key={j}
                    className="px-2 py-1 font-mono text-text-2"
                  >
                    {cell === null || cell === undefined
                      ? "—"
                      : typeof cell === "object"
                      ? JSON.stringify(cell)
                      : String(cell)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function SqlExplorerClient({ sessionId }: Props) {
  const [sql, setSql] = useState(DEFAULT_SQL);
  const [history, setHistory] = useState<string[]>([]);
  const mutation = useExecuteSql(sessionId);

  useEffect(() => {
    setHistory(loadHistory(sessionId));
  }, [sessionId]);

  const onRun = useCallback(() => {
    if (!sql.trim()) return;
    mutation.mutate(
      { sql },
      {
        onSuccess: () => {
          const next = [sql, ...history.filter((h) => h !== sql)].slice(
            0,
            HISTORY_MAX,
          );
          setHistory(next);
          saveHistory(sessionId, next);
        },
      },
    );
  }, [sql, mutation, history, sessionId]);

  const onClearHistory = useCallback(() => {
    setHistory([]);
    saveHistory(sessionId, []);
  }, [sessionId]);

  const error = mutation.error as SqlError | null;
  const result = mutation.data;
  const errorMessage = useMemo(() => {
    if (!error) return null;
    if (error.status === 403)
      return "Console SQL désactivée. Activez sql_console_enabled dans les Settings du serveur.";
    if (error.status === 400) return `Requête refusée : ${error.message}`;
    return `Erreur ${error.status} : ${error.message}`;
  }, [error]);

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1fr_280px]">
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-end gap-3">
          <SnippetsMenu onSelect={(s) => setSql(s.sql)} />
          <Button
            type="button"
            variant="primary"
            size="sm"
            disabled={mutation.isPending || !sql.trim()}
            onClick={onRun}
          >
            {mutation.isPending ? "Exécution…" : "Exécuter"}
          </Button>
        </div>
        <SqlEditor value={sql} onChange={setSql} onSubmit={onRun} />
        {errorMessage && (
          <div
            role="alert"
            className="rounded-md border border-red/40 bg-red/10 px-3 py-2 text-[12px] text-red"
          >
            {errorMessage}
          </div>
        )}
        {result && <ResultsView result={result} />}
      </div>
      <aside className="flex flex-col gap-3 rounded-md border border-line bg-bg-2 p-3">
        <QueryHistory
          history={history}
          onSelect={setSql}
          onClear={onClearHistory}
        />
      </aside>
    </div>
  );
}
