/**
 * T-F-53 — Snippets SQL prêts à l'emploi pour le SQL Explorer.
 *
 * 12 templates correspondant aux questions SEO les plus fréquentes.
 * Schéma DuckDB attendu : table `hits` (timestamp, url, status, bot_family,
 * verified, response_ms, template, user_agent, ip).
 */

export interface SqlSnippet {
  id: string;
  label: string;
  description: string;
  sql: string;
}

export const SQL_SNIPPETS: SqlSnippet[] = [
  {
    id: "top-50-urls",
    label: "Top 50 URLs by hits",
    description: "URLs les plus crawlées tous bots confondus.",
    sql: `SELECT url, COUNT(*) AS hits
FROM hits
GROUP BY url
ORDER BY hits DESC
LIMIT 50;`,
  },
  {
    id: "top-googlebot-urls",
    label: "Top 50 Googlebot URLs",
    description: "URLs vues uniquement par Googlebot.",
    sql: `SELECT url, COUNT(*) AS hits
FROM hits
WHERE bot_family = 'Googlebot' AND verified = true
GROUP BY url
ORDER BY hits DESC
LIMIT 50;`,
  },
  {
    id: "5xx-by-template",
    label: "5xx par template",
    description: "Templates qui consomment des erreurs 500.",
    sql: `SELECT template, COUNT(*) AS hits_5xx
FROM hits
WHERE status >= 500 AND status < 600
GROUP BY template
ORDER BY hits_5xx DESC;`,
  },
  {
    id: "404-top",
    label: "Top 100 URLs 404",
    description: "Pages introuvables le plus crawlées (à rediriger).",
    sql: `SELECT url, COUNT(*) AS hits
FROM hits
WHERE status = 404
GROUP BY url
ORDER BY hits DESC
LIMIT 100;`,
  },
  {
    id: "ai-bot-share",
    label: "Part des bots IA dans le trafic",
    description: "Hits par bot IA et part en %.",
    sql: `SELECT
  bot_family,
  COUNT(*) AS hits,
  ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM hits), 2) AS pct
FROM hits
WHERE bot_family IN ('GPTBot','ClaudeBot','PerplexityBot','CCBot','Bytespider','Amazonbot')
GROUP BY bot_family
ORDER BY hits DESC;`,
  },
  {
    id: "spoof-detection",
    label: "Spoofs (UA bot mais IP non-vérifiée)",
    description: "User-Agent prétendant Googlebot, IP non Google.",
    sql: `SELECT ip, COUNT(*) AS hits
FROM hits
WHERE bot_family = 'Googlebot' AND verified = false
GROUP BY ip
ORDER BY hits DESC
LIMIT 100;`,
  },
  {
    id: "ttfb-p95-by-template",
    label: "TTFB p95 par template",
    description: "Performance backend par template.",
    sql: `SELECT template,
  COUNT(*) AS hits,
  QUANTILE_CONT(response_ms, 0.5) AS p50_ms,
  QUANTILE_CONT(response_ms, 0.95) AS p95_ms
FROM hits
GROUP BY template
ORDER BY p95_ms DESC;`,
  },
  {
    id: "crawl-by-day",
    label: "Crawl Googlebot par jour (timeline)",
    description: "Volume Googlebot quotidien.",
    sql: `SELECT date_trunc('day', timestamp) AS day, COUNT(*) AS hits
FROM hits
WHERE bot_family = 'Googlebot' AND verified = true
GROUP BY day
ORDER BY day;`,
  },
  {
    id: "url-frequency",
    label: "Fréquence de crawl par URL",
    description: "Compte hits sur 30j, identifie URLs sous-crawlées.",
    sql: `SELECT url,
  COUNT(*) AS hits_30d,
  MIN(timestamp) AS first_seen,
  MAX(timestamp) AS last_seen
FROM hits
WHERE bot_family = 'Googlebot' AND verified = true
GROUP BY url
ORDER BY hits_30d ASC
LIMIT 200;`,
  },
  {
    id: "redirect-chains",
    label: "URLs avec beaucoup de 3xx",
    description: "Chaînes potentielles de redirects à plat.",
    sql: `SELECT url, COUNT(*) AS hits_3xx
FROM hits
WHERE status >= 300 AND status < 400
GROUP BY url
ORDER BY hits_3xx DESC
LIMIT 100;`,
  },
  {
    id: "bots-vs-search",
    label: "Search bots vs IA bots (par jour)",
    description: "Stacked timeline : Google/Bing vs IA bots.",
    sql: `SELECT date_trunc('day', timestamp) AS day,
  SUM(CASE WHEN bot_family IN ('Googlebot','Bingbot') THEN 1 ELSE 0 END) AS search_hits,
  SUM(CASE WHEN bot_family IN ('GPTBot','ClaudeBot','PerplexityBot','CCBot') THEN 1 ELSE 0 END) AS ai_hits
FROM hits
GROUP BY day
ORDER BY day;`,
  },
  {
    id: "user-agents-distinct",
    label: "User-Agents distincts (top)",
    description: "Vue exhaustive des UA observés.",
    sql: `SELECT user_agent, COUNT(*) AS hits
FROM hits
GROUP BY user_agent
ORDER BY hits DESC
LIMIT 50;`,
  },
];
