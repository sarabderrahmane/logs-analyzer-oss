/**
 * Onglet « Politique IA » (section Bots & IA) — refonte design Claude Design.
 *
 * Les hits par crawler IA proviennent des bots réellement observés dans la
 * session (résumé dashboard) ; la politique allow/limit/block est un
 * brouillon local qui génère le robots.txt correspondant.
 */

import {
  AiPolicyClient,
  type AiBotInfo,
} from "@/components/sessions/AiPolicyClient";
import { getCachedDashboardSummary } from "@/lib/server/dashboardSummary";

interface PageProps {
  params: Promise<{ id: string }>;
}

/** Crawlers IA suivis par la politique (alias de détection en minuscules). */
const AI_BOTS: Array<{ name: string; sub: string; aliases: string[] }> = [
  {
    name: "GPTBot",
    sub: "OpenAI — entraînement & navigation",
    aliases: ["gptbot", "chatgpt", "chatgpt-user", "oai-searchbot"],
  },
  {
    name: "ClaudeBot",
    sub: "Anthropic — entraînement",
    aliases: ["claudebot", "anthropic-ai"],
  },
  {
    name: "PerplexityBot",
    sub: "Perplexity — réponses citées",
    aliases: ["perplexitybot", "perplexity", "perplexity-user"],
  },
  {
    name: "Google-Extended",
    sub: "Gemini — entraînement",
    aliases: ["google-extended"],
  },
  {
    name: "Bytespider",
    sub: "ByteDance — ignore robots.txt",
    aliases: ["bytespider"],
  },
];

export default async function AiPolicyPage({ params }: PageProps) {
  const { id } = await params;

  let hitsByFamily = new Map<string, number>();
  try {
    const summary = await getCachedDashboardSummary(id);
    hitsByFamily = new Map(
      summary.bots.map((b) => [b.bot_family.toLowerCase().trim(), b.hits]),
    );
  } catch {
    // Résumé indisponible : la table s'affiche sans volumes.
  }

  const bots: AiBotInfo[] = AI_BOTS.map((b) => {
    const hits = b.aliases.reduce(
      (acc, alias) => acc + (hitsByFamily.get(alias) ?? 0),
      0,
    );
    return { name: b.name, sub: b.sub, hits: hits > 0 ? hits : null };
  });

  return (
    <div className="px-[26px] py-[18px]">
      <AiPolicyClient bots={bots} />
    </div>
  );
}
