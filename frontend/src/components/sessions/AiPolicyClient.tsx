"use client";

/**
 * Politique IA — refonte fidèle au design Claude Design (onglet Bots & IA).
 *
 * Table allow / limit / block par crawler IA ; le robots.txt correspondant
 * est généré en direct dans le panneau sombre à droite. Les hits affichés
 * sont les hits réels de la session quand la famille est présente dans les
 * logs (sinon « — »). La politique est un brouillon local : l'app ne pousse
 * rien sur le site.
 */

import { useState } from "react";

import { cn } from "@/lib/cn";

type Policy = "allow" | "limit" | "block";

export interface AiBotInfo {
  name: string;
  sub: string;
  hits: number | null;
}

const POLICIES: Array<{ value: Policy; label: string }> = [
  { value: "allow", label: "Autoriser" },
  { value: "limit", label: "Limiter" },
  { value: "block", label: "Bloquer" },
];

const POLICY_STYLE: Record<Policy, string> = {
  allow: "border-emerald bg-[#E9F7F0] text-emerald",
  limit: "border-amber bg-[#FBF1DF] text-amber",
  block: "border-red bg-[#FDECEA] text-red",
};

const DEFAULT_POLICY: Record<string, Policy> = {
  GPTBot: "allow",
  ClaudeBot: "allow",
  PerplexityBot: "limit",
  "Google-Extended": "allow",
  Bytespider: "block",
};

function robotsPreview(bots: AiBotInfo[], policy: Record<string, Policy>): string {
  return bots
    .map((b) => {
      const p = policy[b.name] ?? "allow";
      if (p === "block") return `User-agent: ${b.name}\nDisallow: /`;
      if (p === "limit")
        return `User-agent: ${b.name}\nDisallow: /recherche\nDisallow: /panier\nCrawl-delay: 10`;
      return `# ${b.name} : autorisé`;
    })
    .join("\n\n");
}

export function AiPolicyClient({ bots }: { bots: AiBotInfo[] }) {
  const [policy, setPolicy] = useState<Record<string, Policy>>(() => ({
    ...DEFAULT_POLICY,
  }));

  return (
    <div className="grid items-start gap-3.5 lg:grid-cols-[minmax(0,1.3fr)_minmax(280px,1fr)]">
      <div className="rounded-[10px] border border-line bg-bg-2 p-4">
        <div className="text-[13px] font-bold text-text">
          Politique de crawl par crawler IA
        </div>
        <div className="mb-1.5 mt-0.5 text-[11.5px] text-text-5">
          Décidez qui peut entraîner ou citer votre contenu — le robots.txt
          correspondant est généré à droite.
        </div>
        {bots.map((bot) => (
          <div
            key={bot.name}
            className="grid grid-cols-[minmax(150px,1fr)_76px_auto] items-center gap-3 border-t border-[#EEF2F6] py-2.5"
          >
            <div className="min-w-0">
              <div className="text-[12.5px] font-semibold text-text">
                {bot.name}
              </div>
              <div className="truncate text-[11px] text-text-5">{bot.sub}</div>
            </div>
            <div className="ui-mono text-right text-[12px] text-text">
              {bot.hits != null ? bot.hits.toLocaleString("fr-FR") : "—"}
            </div>
            <div className="flex gap-1">
              {POLICIES.map((p) => {
                const on = (policy[bot.name] ?? "allow") === p.value;
                return (
                  <button
                    key={p.value}
                    type="button"
                    aria-pressed={on}
                    onClick={() =>
                      setPolicy((prev) => ({ ...prev, [bot.name]: p.value }))
                    }
                    className={cn(
                      "whitespace-nowrap rounded-md border px-2.5 py-1 text-[11px] font-semibold transition",
                      on
                        ? POLICY_STYLE[p.value]
                        : "border-line-2 bg-bg-2 text-text-5 hover:text-text-3",
                    )}
                  >
                    {p.label}
                  </button>
                );
              })}
            </div>
          </div>
        ))}
        <div className="mt-2.5 rounded-lg border border-[#F0E2C6] bg-[#FDFAF2] px-3 py-2.5 text-[11.5px] leading-relaxed text-text-3 [text-wrap:pretty]">
          Bytespider ignore robots.txt : le blocage effectif passe par une
          règle WAF sur ses plages IP (à ajouter au plan d&apos;action).
        </div>
      </div>

      <div className="rounded-[10px] bg-[#101828] p-4">
        <div className="mb-2.5 text-[10.5px] font-bold uppercase tracking-[0.1em] text-[#98A2B3]">
          robots.txt généré
        </div>
        <pre className="ui-mono m-0 whitespace-pre-wrap text-[11.5px] leading-[1.7] text-[#C9F5DC]">
          {robotsPreview(bots, policy)}
        </pre>
      </div>
    </div>
  );
}
