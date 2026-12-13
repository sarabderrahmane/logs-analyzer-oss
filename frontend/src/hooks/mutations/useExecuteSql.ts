"use client";

/**
 * T-F-53 — Hook mutation pour exécuter du SQL contre la session DuckDB.
 *
 * Backend prévu (T-B-37) :
 *   POST /api/v1/sessions/{id}/sql
 *     body: { query: string, max_rows?: number }
 *   → { columns: string[], rows: unknown[][], elapsed_ms: number, row_count: number }
 *   ou 403 si Settings.sql_console_enabled=false
 *   ou 400 si DDL/DML refusé (read-only sandbox)
 */
import { useMutation } from "@tanstack/react-query";

export interface SqlResult {
  columns: string[];
  rows: unknown[][];
  elapsed_ms: number;
  row_count: number;
}

export interface SqlError {
  status: number;
  message: string;
}

export function useExecuteSql(sessionId: string) {
  return useMutation<SqlResult, SqlError, { sql: string; maxRows?: number }>({
    mutationFn: async ({ sql, maxRows }) => {
      const res = await fetch(`/api/v1/sessions/${sessionId}/sql`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: sql, max_rows: maxRows ?? 1000 }),
      });
      if (!res.ok) {
        let message = `HTTP ${res.status}`;
        try {
          const body = await res.json();
          if (typeof body === "object" && body && "detail" in body) {
            const detail = (body as { detail: unknown }).detail;
            message = typeof detail === "string" ? detail : JSON.stringify(detail);
          }
        } catch {
          // ignore parse errors, keep generic message
        }
        throw { status: res.status, message } satisfies SqlError;
      }
      return (await res.json()) as SqlResult;
    },
  });
}
