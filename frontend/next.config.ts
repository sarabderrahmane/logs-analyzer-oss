import type { NextConfig } from "next";

// T-F-14 — bundle analyzer optionnel, activé via ANALYZE=true.
// L'import est dynamique pour ne pas charger les hooks Webpack en
// production normale.
//
// Usage : `ANALYZE=true npm run build`
//   → produit .next/analyze/{client.html, edge.html, nodejs.html}
//
// Le require est typé `unknown` pour ne pas peupler les types globaux
// avec les ambiants du package.
type BundleAnalyzerFn = (
  options: { enabled: boolean; openAnalyzer?: boolean },
) => (cfg: NextConfig) => NextConfig;
// eslint-disable-next-line @typescript-eslint/no-require-imports
const withBundleAnalyzer = (require("@next/bundle-analyzer") as BundleAnalyzerFn)(
  {
    enabled: process.env.ANALYZE === "true",
    openAnalyzer: false,
  },
);

// Phase 5.1 (audit UX, navigation par objectifs) — les pages de session
// sont regroupées sous des segments « parcours métier » :
//   waste/      Où gaspille-t-on le crawl ?
//   neglected/  Pages stratégiques délaissées
//   bots/       Qui me crawle ? (bots & IA)
//   changes/    Quoi de neuf depuis la release ?
//   tools/      Atelier (mode expert)
//   data/       Données & confiance
// Les anciennes URLs plates restent servies via redirection 308 :
// liens externes, favoris et vues partagées (#s=/#q=, le hash survit à
// la redirection côté navigateur) continuent de fonctionner.
const MOVED_SESSION_ROUTES: Record<string, string> = {
  orphans: "waste/orphans",
  templates: "waste/templates",
  "crawl-x-logs": "waste/crawl-x-logs",
  performance: "waste/performance",
  stale: "neglected/stale",
  "desindexation-risk": "neglected/desindexation-risk",
  health: "neglected/health",
  gsc: "neglected/gsc",
  "crawl-by-bot": "bots/crawl-by-bot",
  "ai-bots": "bots/ai-bots",
  geo: "bots/geo",
  "mobile-first": "bots/mobile-first",
  "spoof-radar": "bots/spoof-radar",
  annotations: "changes/annotations",
  explore: "tools/explore",
  "sql-explorer": "tools/sql-explorer",
  dashboard: "tools/dashboard",
  "scheduled-exports": "tools/scheduled-exports",
  "log-manager": "data/log-manager",
  crawlobserver: "data/crawlobserver",
  audit: "data/audit",
};

const baseConfig: NextConfig = {
  async redirects() {
    return Object.entries(MOVED_SESSION_ROUTES).map(([from, to]) => ({
      source: `/sessions/:id/${from}`,
      destination: `/sessions/:id/${to}`,
      permanent: true,
    }));
  },
  // Image Docker prod : `next start` autonome (server.js + node_modules
  // élagués) — cf frontend/Dockerfile.prod.
  output: "standalone",
  // Sans cette option Next.js 15 plafonne le body proxy a 10 MB et tronque
  // silencieusement les uploads plus gros (le backend recoit un multipart
  // corrompu et renvoie 400/500). Les uploads logs peuvent depasser 1 Go
  // (archive .zip / .rar de logs journaliers), on aligne donc la limite
  // sur celle du backend (Settings.max_upload_bytes = 2 Go).
  experimental: {
    middlewareClientMaxBodySize: "2gb",
  },
  // NB : plus de rewrite `/api/:path*` → backend. Le proxy authentifié
  // ``src/app/api/[...path]/route.ts`` (BFF, audit P0.1) prend le relais :
  // il injecte le Bearer depuis le cookie HttpOnly et streame uploads/SSE.
  // Un rewrite passerait TOUT sans auth — c'était le défaut d'origine.
};

export default withBundleAnalyzer(baseConfig);
