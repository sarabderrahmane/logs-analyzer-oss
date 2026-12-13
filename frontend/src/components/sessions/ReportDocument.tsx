/**
 * Rapport client — document imprimable (refonte fidèle au design Claude
 * Design). Toutes les valeurs sont réelles (session + résumé) ; la santé
 * reprend l'heuristique de la vue d'ensemble (100 − gaspillage − 5xx). Les
 * « points clés » sont générés par règles à partir des chiffres réels — pas
 * de narration inventée.
 */

import { getCachedDashboardSummary } from "@/lib/server/dashboardSummary";
import { type Session } from "@/lib/api";

import { ReportPlanSection } from "./ReportPlanSection";

const compact = new Intl.NumberFormat("fr-FR", {
  notation: "compact",
  maximumFractionDigits: 2,
});

const longDate = (v: string | null | undefined) =>
  v
    ? new Date(v).toLocaleDateString("fr-FR", {
        day: "numeric",
        month: "long",
        year: "numeric",
      })
    : null;

function Kpi({
  label,
  value,
  valueClass = "text-text",
  sub,
}: {
  label: string;
  value: string;
  valueClass?: string;
  sub?: string;
}) {
  return (
    <div>
      <div className="text-[10px] font-bold uppercase tracking-[0.09em] text-text-4">
        {label}
      </div>
      <div className={`ui-mono mt-1 text-[22px] font-semibold ${valueClass}`}>
        {value}
      </div>
      {sub && <div className="text-[11px] text-text-5">{sub}</div>}
    </div>
  );
}

export async function ReportDocument({ session }: { session: Session }) {
  const summary = await getCachedDashboardSummary(session.id).catch(() => null);
  const waste = summary?.waste ?? null;

  const total = session.total_hits ?? 0;
  const gb = session.googlebot_hits ?? 0;
  const ai = session.ai_bot_hits ?? 0;
  const spoofs = session.spoofed_hits ?? 0;
  const gbPct = total > 0 ? Math.round((gb / total) * 100) : 0;
  const aiPct = total > 0 ? Math.round((ai / total) * 100) : 0;
  const health = waste
    ? Math.max(0, Math.min(100, Math.round(100 - waste.waste_pct - waste.pct_5xx)))
    : null;

  const host = (() => {
    try {
      return new URL(session.site_url).host;
    } catch {
      return session.site_url;
    }
  })();
  const from = longDate(session.window_start);
  const to = longDate(session.window_end);
  const today = new Date().toLocaleDateString("fr-FR", {
    day: "numeric",
    month: "long",
    year: "numeric",
  });

  // Points clés générés par règles depuis les chiffres réels.
  const points: Array<{ tone: string; text: string }> = [];
  if (waste && waste.pct_4xx >= 5) {
    points.push({
      tone: "text-red",
      text: `${Math.round(waste.pct_4xx)} % des hits bots tombent sur des erreurs 4xx (${compact.format(waste.hits_4xx)} hits) — budget de crawl directement perdu.`,
    });
  }
  if (waste && waste.pct_5xx >= 1) {
    points.push({
      tone: "text-red",
      text: `${Math.round(waste.pct_5xx)} % d'erreurs serveur 5xx (${compact.format(waste.hits_5xx)} hits) — à corriger en priorité, elles dégradent le crawl et l'indexation.`,
    });
  }
  if (waste && waste.pct_with_params >= 10) {
    points.push({
      tone: "text-amber",
      text: `${Math.round(waste.pct_with_params)} % du crawl part sur des URLs à paramètres — candidates à une politique robots.txt / canonique.`,
    });
  }
  if (spoofs > 0) {
    points.push({
      tone: "text-amber",
      text: `${compact.format(spoofs)} hits de faux bots filtrés (UA usurpée, IP hors plages officielles) — exclus de toutes les métriques.`,
    });
  }
  if (aiPct >= 1) {
    points.push({
      tone: "text-violet",
      text: `Les crawlers IA (GPTBot, ClaudeBot, Perplexity…) représentent ${aiPct} % du crawl — une politique robots.txt dédiée est recommandée.`,
    });
  }

  return (
    <div className="rounded-xl border border-line bg-bg-2 px-[42px] py-[38px] print:border-0">
      {/* En-tête */}
      <div className="flex items-start justify-between border-b-2 border-text pb-[22px]">
        <div>
          <div className="text-[10.5px] font-bold uppercase tracking-[0.14em] text-text-4">
            Rapport d&apos;analyse de logs
          </div>
          <div className="mt-1.5 text-[24px] font-bold tracking-[-0.02em] text-text">
            {host} — {session.label}
          </div>
          <div className="mt-1 text-[12.5px] text-text-3">
            {from && to ? `Période : ${from} → ${to} · ` : ""}bots vérifiés
            uniquement · généré le {today}
          </div>
        </div>
        <div
          aria-hidden
          className="flex h-[52px] w-[52px] shrink-0 items-center justify-center rounded-[10px] bg-blue text-[22px] font-bold text-white"
        >
          {host.charAt(0).toUpperCase()}
        </div>
      </div>

      {/* KPIs */}
      <div className="my-6 grid grid-cols-2 gap-3.5 sm:grid-cols-3">
        <Kpi
          label="Hits bots vérifiés"
          value={total > 0 ? compact.format(total) : "—"}
        />
        <Kpi
          label="Part Googlebot"
          value={total > 0 ? `${gbPct} %` : "—"}
          sub={`${compact.format(gb)} hits`}
        />
        <Kpi
          label="Santé du crawl"
          value={health != null ? `${health} / 100` : "—"}
          sub="heuristique gaspillage + erreurs"
        />
        <Kpi
          label="Budget gaspillé"
          value={waste ? `${Math.round(waste.waste_pct)} %` : "—"}
          valueClass="text-amber"
        />
        <Kpi
          label="Crawl IA"
          value={total > 0 ? `${aiPct} %` : "—"}
          valueClass="text-violet"
        />
        <Kpi
          label="Spoofs filtrés"
          value={compact.format(spoofs)}
          valueClass={spoofs > 0 ? "text-red" : "text-text"}
        />
      </div>

      {/* Lecture */}
      <div className="mb-2 text-[13px] font-bold text-text">
        Lecture de la période
      </div>
      <div className="mb-[22px] text-[12.5px] leading-[1.65] text-text-2 [text-wrap:pretty]">
        Sur la période analysée, {compact.format(total)} hits de bots vérifiés
        ont été observés, dont {gbPct} % pour Googlebot
        {waste
          ? ` ; ${Math.round(waste.waste_pct)} % du budget de crawl part sur des URLs sans valeur (erreurs, paramètres, non-indexables)`
          : ""}
        {aiPct >= 1 ? ` ; les crawlers IA pèsent ${aiPct} % du crawl` : ""}.
      </div>

      {/* Points clés */}
      {points.length > 0 && (
        <>
          <div className="mb-2 text-[13px] font-bold text-text">Points clés</div>
          <div className="mb-[22px] flex flex-col gap-2">
            {points.map((p, i) => (
              <div key={i} className="flex gap-2.5 text-[12.5px] text-text-2">
                <span className={`ui-mono shrink-0 font-semibold ${p.tone}`}>
                  {String(i + 1).padStart(2, "0")}
                </span>
                <span className="[text-wrap:pretty]">{p.text}</span>
              </div>
            ))}
          </div>
        </>
      )}

      {/* Plan d'action */}
      <div className="mb-2 text-[13px] font-bold text-text">
        Plan d&apos;action priorisé
      </div>
      <ReportPlanSection sessionId={session.id} />

      <div className="border-t border-[#EEF2F6] pt-3.5 text-[10.5px] text-text-5">
        Généré avec Logs Analyzer · données issues des logs serveur, bots
        vérifiés par reverse DNS · {host}
      </div>
    </div>
  );
}
