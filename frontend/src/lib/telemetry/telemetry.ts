/**
 * T-F-59 — Telemetry opt-in (anonyme, OSS metrics).
 *
 * Strict opt-in : pas d'envoi tant que l'utilisateur n'a pas consenti.
 * Consentement persisté en localStorage. Trois états : "unset" (pas
 * encore demandé), "granted", "denied".
 *
 * Pas d'identifiant utilisateur. On collecte :
 *   - install_id : random UUID local (regénéré à révocation)
 *   - region    : Intl.DateTimeFormat().resolvedOptions().timeZone
 *   - lang      : navigator.language
 *   - app_version : build version (NEXT_PUBLIC_APP_VERSION ou "dev")
 *   - event     : "session_start" | "feature_used"
 *
 * Endpoint d'opt-in (à externaliser en .env) : POST /telemetry
 */

const CONSENT_KEY = "logs-analyzer.telemetry.consent";
const INSTALL_ID_KEY = "logs-analyzer.telemetry.install_id";

export type TelemetryConsent = "unset" | "granted" | "denied";

export function getConsent(): TelemetryConsent {
  if (typeof window === "undefined") return "unset";
  try {
    const v = window.localStorage.getItem(CONSENT_KEY);
    if (v === "granted" || v === "denied") return v;
    return "unset";
  } catch {
    return "unset";
  }
}

export function setConsent(c: TelemetryConsent): void {
  if (typeof window === "undefined") return;
  try {
    if (c === "unset") window.localStorage.removeItem(CONSENT_KEY);
    else window.localStorage.setItem(CONSENT_KEY, c);
  } catch {
    // ignore
  }
}

function uuid(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}

export function getInstallId(): string {
  if (typeof window === "undefined") return "ssr";
  try {
    let v = window.localStorage.getItem(INSTALL_ID_KEY);
    if (!v) {
      v = uuid();
      window.localStorage.setItem(INSTALL_ID_KEY, v);
    }
    return v;
  } catch {
    return "anonymous";
  }
}

export function rotateInstallId(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(INSTALL_ID_KEY);
  } catch {
    // ignore
  }
}

export interface TelemetryEvent {
  event: string;
  install_id: string;
  region: string;
  lang: string;
  app_version: string;
  ts: string;
}

export function buildEvent(name: string): TelemetryEvent | null {
  if (typeof window === "undefined") return null;
  if (getConsent() !== "granted") return null;
  const region =
    Intl.DateTimeFormat().resolvedOptions().timeZone || "unknown";
  return {
    event: name,
    install_id: getInstallId(),
    region,
    lang: navigator.language || "unknown",
    app_version: process.env.NEXT_PUBLIC_APP_VERSION ?? "dev",
    ts: new Date().toISOString(),
  };
}

export function track(name: string): void {
  const evt = buildEvent(name);
  if (!evt) return;
  try {
    // Best-effort beacon ; tolère échec silencieux.
    void fetch("/api/v1/telemetry", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(evt),
      keepalive: true,
    }).catch(() => undefined);
  } catch {
    // ignore
  }
}
