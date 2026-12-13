/**
 * T-F-58 — Onboarding tour : scénario en 8 étapes.
 *
 * Pas de dépendance externe (driver.js / shepherd / joyride). Le composant
 * Tour rend une simple modale séquentielle. Chaque étape pointe (à titre
 * informatif) vers le sélecteur CSS d'un élément clé de l'app.
 */

export interface TourStep {
  id: string;
  title: string;
  body: string;
  /** Sélecteur informatif — le tour est désactivé hors-page. */
  hint?: string;
}

export const TOUR_STEPS: TourStep[] = [
  {
    id: "welcome",
    title: "Bienvenue dans Logs Analyzer",
    body: "Visualisez les logs d'accès des bots SE et IA, détectez les spoofs, identifiez les pages crawlées orphelines, et comparez vos sessions avant/après migration.",
  },
  {
    id: "upload",
    title: "1. Uploadez vos logs",
    body: "Page Sessions → Nouvelle session. Glissez-déposez un fichier (Apache Combined, JSON, Cloudflare Logpush, .gz OK). L'ingestion démarre automatiquement.",
    hint: "/upload",
  },
  {
    id: "wait",
    title: "2. Patientez (3-30s par GB)",
    body: "Le statut passe de created → processing → processed. La page poll automatiquement.",
  },
  {
    id: "detail",
    title: "3. Vue d'ensemble session",
    body: "KPIs hits / Googlebot verified / IA bots / spoofs. Status codes, timeline, top URLs. Sous-navigation pour accéder aux pages dédiées.",
  },
  {
    id: "explore",
    title: "4. Workbench Explore",
    body: "Filtres DSL multi-conditions, agrégations dynamiques, presets SEO (orphans, désindexation, etc.). Sauvegardez une vue pour réutiliser.",
  },
  {
    id: "compare",
    title: "5. Compare 2 sessions",
    body: "Deltas KPIs colorés (vert/rouge contextuel), timeline overlaid, diff URLs gagnées/perdues. Idéal pour audit pré/post migration.",
    hint: "/sessions/compare",
  },
  {
    id: "alerts",
    title: "6. Alerts + Integrations",
    body: "Configurez des règles (drop Googlebot, pic 5xx, spoof spike) avec push Slack/email/webhook. Évaluation par scheduler.",
    hint: "/alerts",
  },
  {
    id: "ready",
    title: "Prêt ! Bonne analyse",
    body: "Vous pourrez relancer le tour depuis Settings. Bonne hygiène de log !",
  },
];

const STORAGE_KEY = "logs-analyzer.onboarding.dismissed";

export function isOnboardingDismissed(): boolean {
  if (typeof window === "undefined") return true;
  try {
    return window.localStorage.getItem(STORAGE_KEY) === "1";
  } catch {
    return true;
  }
}

export function dismissOnboarding(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, "1");
  } catch {
    // ignore
  }
}

export function resetOnboarding(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    // ignore
  }
}
