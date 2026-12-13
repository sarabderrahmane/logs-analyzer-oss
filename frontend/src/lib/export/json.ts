/**
 * T-F-31 — Export JSON (minify ou pretty).
 */

export function rowsToJson(
  rows: Array<Record<string, unknown>>,
  opts: { pretty?: boolean } = {},
): string {
  return JSON.stringify(rows, null, opts.pretty ? 2 : 0);
}

export function downloadJson(filename: string, content: string): void {
  if (typeof window === "undefined") return;
  const blob = new Blob([content], { type: "application/json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
