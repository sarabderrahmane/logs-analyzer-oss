/**
 * T-F-31 — Sérialisation CSV minimale, sans dépendance externe.
 *
 * RFC 4180 : champ entouré de `"` ssi il contient `,`, `"`, `\r` ou `\n`.
 * Les `"` internes sont doublés.
 */

export function escapeCsvCell(value: unknown): string {
  if (value === null || value === undefined) return "";
  const s = String(value);
  if (/[",\r\n]/.test(s)) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

export interface CsvExportOptions {
  /** Délimiteur (default `,`). Utiliser `;` pour un CSV Excel-FR. */
  delimiter?: string;
  /** Clé d'extraction depuis chaque row. Si absent, on utilise les keys du 1er row. */
  columns?: string[];
  /** Si false, n'inclut pas l'entête. Default true. */
  includeHeader?: boolean;
}

export function rowsToCsv(
  rows: Array<Record<string, unknown>>,
  opts: CsvExportOptions = {},
): string {
  const delimiter = opts.delimiter ?? ",";
  const includeHeader = opts.includeHeader ?? true;
  if (rows.length === 0) return includeHeader && opts.columns
    ? opts.columns.join(delimiter)
    : "";

  const cols = opts.columns ?? Object.keys(rows[0]);
  const lines: string[] = [];
  if (includeHeader) {
    lines.push(cols.map(escapeCsvCell).join(delimiter));
  }
  for (const row of rows) {
    lines.push(cols.map((c) => escapeCsvCell(row[c])).join(delimiter));
  }
  return lines.join("\r\n");
}

/**
 * Déclenche un download navigateur d'un blob CSV. No-op côté serveur.
 */
export function downloadCsv(filename: string, content: string): void {
  if (typeof window === "undefined") return;
  const blob = new Blob(["﻿" + content], {
    type: "text/csv;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
