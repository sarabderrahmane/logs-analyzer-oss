/**
 * Vue d'ensemble — rangée héro : jauge « Santé du crawl » + grille de 6 KPIs
 * (refonte fidèle au design Claude Design).
 *
 * Toutes les valeurs viennent des données réelles de la session. Le score de
 * santé est une heuristique transparente dérivée du résumé :
 *   santé = 100 − gaspillage (%) − pct_5xx (pénalité erreurs serveur),
 * borné à [0, 100]. Les KPIs sans source de données affichent « — ».
 */

import Link from "next/link";

import { getCachedDashboardSummary } from "@/lib/server/dashboardSummary";
import { type Session } from "@/lib/api";

import { RiskPagesKpi } from "./RiskPagesKpi";

const R = 58;
const CIRC = 2 * Math.PI * R;

function healthColor(score: number): string {
  if (score >= 70) return "#12915F";
  if (score >= 50) return "#B45309";
  return "#D92D20";
}

function Gauge({ score }: { score: number }) {
  const dash = (score / 100) * CIRC;
  return (
    <svg viewBox="0 0 140 140" width="148" height="148" className="my-2.5">
      <circle cx="70" cy="70" r={R} fill="none" stroke="#EEF2F6" strokeWidth="11" />
      <g transform="rotate(-90 70 70)">
        <circle
          cx="70"
          cy="70"
          r={R}
          fill="none"
          stroke={healthColor(score)}
          strokeWidth="11"
          strokeLinecap="round"
          strokeDasharray={`${dash} ${CIRC - dash}`}
        />
      </g>
      <text
        x="70"
        y="70"
        textAnchor="middle"
        className="ui-mono"
        style={{ fontSize: 34, fontWeight: 600, fill: "#101828" }}
      >
        {score}
      </text>
      <text x="70" y="90" textAnchor="middle" style={{ fontSize: 10, fill: "#8A97A8" }}>
        / 100
      </text>
    </svg>
  );
}

function Kpi({
  label,
  value,
  valueClass = "text-text",
  delta,
  deltaClass = "text-emerald",
  sub,
}: {
  label: string;
  value: string;
  valueClass?: string;
  delta?: string;
  deltaClass?: string;
  sub: string;
}) {
  return (
    <div className="rounded-[10px] border border-line bg-bg-2 px-[15px] py-[13px]">
      <div className="text-[10px] font-bold uppercase tracking-[0.09em] text-text-4">
        {label}
      </div>
      <div className="mt-1.5 flex items-baseline gap-[7px] whitespace-nowrap">
        <span className={`ui-mono text-[20px] font-semibold ${valueClass}`}>
          {value}
        </span>
        {delta && (
          <span className={`text-[11px] font-semibold ${deltaClass}`}>{delta}</span>
        )}
      </div>
      <div className="mt-0.5 text-[11px] text-text-5">{sub}</div>
    </div>
  );
}

const compact = new Intl.NumberFormat("fr-FR", {
  notation: "compact",
  maximumFractionDigits: 2,
});

export async function OverviewHero({ session }: { session: Session }) {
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

  return (
    <div className="mb-3.5 grid gap-3.5 lg:grid-cols-[290px_minmax(0,1fr)]">
      <div className="flex flex-col items-center rounded-[10px] border border-line bg-bg-2 p-4">
        <div className="self-start text-[10px] font-bold uppercase tracking-[0.09em] text-text-4">
          Santé du crawl
        </div>
        {health != null && waste ? (
          <>
            <span
              title={`Calcul : 100 − gaspillage (${waste.waste_pct.toFixed(1).replace(".", ",")} %) − erreurs 5xx (${waste.pct_5xx.toFixed(1).replace(".", ",")} %) = ${health}`}
              className="cursor-help"
            >
              <Gauge score={health} />
            </span>
            <div className="mt-1.5 text-center text-[11.5px] text-text-3 [text-wrap:pretty]">
              Heuristique : 100 − gaspillage − erreurs serveur —{" "}
              <Link href={`/sessions/${session.id}/insights`} className="cursor-pointer">
                voir les anomalies
              </Link>
            </div>
          </>
        ) : (
          <div className="flex flex-1 items-center text-[12px] text-text-5">
            Résumé indisponible
          </div>
        )}
      </div>

      <div className="grid auto-rows-fr grid-cols-[repeat(auto-fit,minmax(160px,1fr))] gap-3">
        <Kpi
          label="Hits bots"
          value={total > 0 ? compact.format(total) : "—"}
          sub="bots vérifiés, période de la session"
        />
        <Kpi
          label="Part Googlebot"
          value={total > 0 ? `${gbPct} %` : "—"}
          sub={`${compact.format(gb)} hits`}
        />
        <Kpi
          label="Bots IA"
          value={total > 0 ? `${aiPct} %` : "—"}
          valueClass="text-violet"
          sub="GPTBot, ClaudeBot, Perplexity…"
        />
        <Kpi
          label="Gaspillage"
          value={waste ? `${Math.round(waste.waste_pct)} %` : "—"}
          valueClass="text-amber"
          sub={
            waste
              ? `${compact.format(waste.hits_4xx + waste.hits_5xx)} hits sur erreurs`
              : "budget de crawl perdu"
          }
        />
        <RiskPagesKpi sessionId={session.id} />
        <Kpi
          label="Spoofs filtrés"
          value={spoofs > 0 ? compact.format(spoofs) : "0"}
          sub="UA usurpée, IP hors plages officielles"
        />
      </div>
    </div>
  );
}
