/**
 * F5-10 — Persistance localStorage du layout DashboardComposer par session.
 *
 * Clé : `logs-analyzer/dashboard/{sessionId}`. Les layouts sont stockés
 * sous forme JSON sérialisable. Robuste face aux quota errors et au
 * server-side render (pas de window).
 */

export interface WidgetInstance {
  /** UUID local — permet d'instancier plusieurs fois le même widget. */
  instanceId: string;
  /** Identifiant du widget dans la registry. */
  widgetId: string;
}

export interface DashboardLayout {
  widgets: WidgetInstance[];
  updatedAt: string;
}

export const DASHBOARD_STORAGE_PREFIX = "logs-analyzer/dashboard/";

export function dashboardKey(sessionId: string): string {
  return `${DASHBOARD_STORAGE_PREFIX}${sessionId}`;
}

export function loadDashboard(sessionId: string): DashboardLayout | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(dashboardKey(sessionId));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as DashboardLayout;
    if (!parsed || !Array.isArray(parsed.widgets)) return null;
    return parsed;
  } catch {
    return null;
  }
}

export function saveDashboard(
  sessionId: string,
  widgets: WidgetInstance[],
): DashboardLayout {
  const layout: DashboardLayout = {
    widgets,
    updatedAt: new Date().toISOString(),
  };
  if (typeof window === "undefined") return layout;
  try {
    window.localStorage.setItem(dashboardKey(sessionId), JSON.stringify(layout));
  } catch {
    // Quota / private mode — silently ignore, layout reste en mémoire.
  }
  return layout;
}

export function clearDashboard(sessionId: string): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(dashboardKey(sessionId));
  } catch {
    // ignore
  }
}

export function newInstanceId(): string {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return `w-${Math.random().toString(36).slice(2, 10)}-${Date.now()}`;
}
