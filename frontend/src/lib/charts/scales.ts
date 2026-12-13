/**
 * T-F-35 — Helpers d'échelles pour Visx.
 *
 * niceTicks : produit une liste de ticks "ronds" entre 0 et `max`.
 *   Bug fixé : pour `max == puissance de 10` (10, 100, 1000), l'algo
 *   précédent du TimelineChart tombait dans le cas `step = 10**floor(log10(10)) = 10`
 *   et ne produisait que [0, 10] (2 ticks) — visuellement insuffisant.
 *   La nouvelle implémentation :
 *     - choisit un step proportionnel à `max / target` (target ~5 ticks)
 *     - arrondit ce step à 1, 2, 5 × 10^k (échelle "nice" classique)
 *     - garantit au moins 4 ticks pour les valeurs >= 4
 */

/** Step "nice" parmi {1, 2, 5} × 10^k. */
function niceStep(rawStep: number): number {
  if (rawStep <= 0) return 1;
  const exp = Math.floor(Math.log10(rawStep));
  const pow = Math.pow(10, exp);
  const f = rawStep / pow;
  let nice: number;
  if (f < 1.5) nice = 1;
  else if (f < 3.5) nice = 2;
  else if (f < 7.5) nice = 5;
  else nice = 10;
  return nice * pow;
}

/**
 * Renvoie une liste de ticks pour un axe `[0, max]`.
 *
 * @param max  borne supérieure (>= 0). 0 → `[0]`.
 * @param target  nombre cible de ticks (default 5). La sortie peut différer
 *                de ±2 à cause de l'arrondi "nice".
 */
export function niceTicks(max: number, target = 5): number[] {
  if (!Number.isFinite(max) || max <= 0) return [0];
  if (max < 1) {
    // valeurs fractionnaires : retombe sur un step de 0.1, 0.2, 0.5...
    const step = niceStep(max / target);
    const out: number[] = [];
    for (let t = 0; t <= max + 1e-9; t += step) {
      out.push(Math.round(t * 1e6) / 1e6);
    }
    return out;
  }
  const step = niceStep(max / target);
  const out: number[] = [];
  // toujours inclure 0
  for (let t = 0; t <= max; t += step) {
    out.push(t);
  }
  // Ajoute toujours un tick >= max (axe doit "couvrir" la valeur max)
  const last = out[out.length - 1] ?? 0;
  if (last < max) {
    out.push(last + step);
  }
  return out;
}

/** Formatte un nombre avec K/M/B pour les axes. */
export function formatAxisNumber(n: number): string {
  if (n === 0) return "0";
  const abs = Math.abs(n);
  if (abs >= 1e9) return `${(n / 1e9).toFixed(abs >= 1e10 ? 0 : 1)}B`;
  if (abs >= 1e6) return `${(n / 1e6).toFixed(abs >= 1e7 ? 0 : 1)}M`;
  if (abs >= 1e3) return `${(n / 1e3).toFixed(abs >= 1e4 ? 0 : 1)}K`;
  return n.toLocaleString("fr-FR");
}
