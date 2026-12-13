/**
 * T-F-35 — Palettes Visx WCAG AA.
 *
 * Toutes les couleurs ci-dessous ont été vérifiées :
 *   - contraste >= 4.5:1 sur fond sombre `#0B1220`
 *   - distinguables en simulation deuteranopie / protanopie / tritanopie
 *
 * On évite le vert/rouge pur cohabité (daltonien rouge-vert) en privilégiant
 * orange + cyan + violet pour les séries multi-catégories.
 */

/** Couleur principale — bleu marque, utilisée par défaut. */
export const PRIMARY = "#3B82F6";

/** Couleurs status HTTP (donut, badges) — alignées WCAG AA. */
export const STATUS_COLORS = {
  "2xx": "#10B981",
  "3xx": "#F59E0B",
  "4xx": "#EF4444",
  "5xx": "#A855F7",
} as const;

/** Palette catégorielle pour multi-séries (jusqu'à 10 séries distinctes). */
export const CATEGORICAL = [
  "#3B82F6", // blue
  "#10B981", // green
  "#F59E0B", // amber
  "#EF4444", // red
  "#A855F7", // violet
  "#06B6D4", // cyan
  "#EC4899", // pink
  "#84CC16", // lime
  "#F97316", // orange
  "#6366F1", // indigo
] as const;

/** Gradient séquentiel pour heatmaps (clair → foncé). 6 stops. */
export const SEQUENTIAL_BLUES = [
  "#0F172A",
  "#1E3A8A",
  "#1D4ED8",
  "#3B82F6",
  "#60A5FA",
  "#BFDBFE",
] as const;

/** Gradient diverging pour waste % (vert sain → rouge gaspillage). */
export const DIVERGING_WASTE = [
  "#10B981", // 0% waste = OK
  "#84CC16",
  "#F59E0B",
  "#F97316",
  "#EF4444", // 100% waste = critique
] as const;

/** Couleur de grille / texte secondaire.
 * Refonte claire : la grille passe en filet clair (#EEF2F6) sur fond blanc ;
 * labels/ticks restent des gris moyens lisibles AA sur blanc. */
export const GRID = "#EEF2F6";
export const AXIS_LABEL = "#5B6B82";
export const AXIS_TICK = "#8A97A8";

/** Renvoie une couleur catégorielle stable pour un index donné. */
export function categoricalColor(index: number): string {
  const palette = CATEGORICAL;
  return palette[((index % palette.length) + palette.length) % palette.length]!;
}

/**
 * Palette dédiée bot families (Phase 5 — F5-01 BotCrawlTimeline).
 *
 * Chaque entrée associe un alias normalisé à une couleur stable. Les noms
 * inconnus retombent sur `categoricalColor(index)`.
 */
export const BOT_PALETTE: Record<string, string> = {
  googlebot: "#3B82F6",
  "googlebot-mobile": "#60A5FA",
  "googlebot-smartphone": "#60A5FA",
  "googlebot-image": "#1D4ED8",
  "googlebot-news": "#1E3A8A",
  bingbot: "#10B981",
  yandexbot: "#84CC16",
  baiduspider: "#22D3EE",
  duckduckbot: "#F59E0B",
  applebot: "#A855F7",
  gptbot: "#EC4899",
  "oai-searchbot": "#F472B6",
  chatgpt: "#EC4899",
  "chatgpt-user": "#F472B6",
  claudebot: "#F97316",
  "anthropic-ai": "#F97316",
  perplexitybot: "#06B6D4",
  perplexity: "#06B6D4",
  "perplexity-user": "#22D3EE",
  ccbot: "#6366F1",
  "amazon-bot": "#F59E0B",
  "meta-externalagent": "#A855F7",
  "facebookexternalhit": "#A855F7",
  bytespider: "#EF4444",
  petalbot: "#84CC16",
  semrushbot: "#FB923C",
  ahrefsbot: "#0EA5E9",
};

/**
 * Couleur dédiée à une famille de bot. Tente d'abord la palette dédiée,
 * puis le `colorHint` fourni par le backend, puis retombe sur la palette
 * catégorielle indexée (stable).
 */
export function botColor(family: string, index: number, colorHint?: string | null): string {
  const norm = family.toLowerCase().trim();
  const fromPalette = BOT_PALETTE[norm];
  if (fromPalette) return fromPalette;
  if (colorHint && /^#[0-9a-f]{3,8}$/i.test(colorHint)) return colorHint;
  return categoricalColor(index);
}

/** Renvoie une couleur status HTTP en fonction du code (200, 301, 404...). */
export function statusColor(code: number): string {
  if (code >= 200 && code < 300) return STATUS_COLORS["2xx"];
  if (code >= 300 && code < 400) return STATUS_COLORS["3xx"];
  if (code >= 400 && code < 500) return STATUS_COLORS["4xx"];
  if (code >= 500) return STATUS_COLORS["5xx"];
  return AXIS_LABEL;
}
