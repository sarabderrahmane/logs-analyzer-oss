import Link from "next/link";

import {
  SessionsListRow,
  type SessionEnrich,
} from "@/components/sessions/SessionsListRow";
import { getCachedDashboardSummary } from "@/lib/server/dashboardSummary";
import { listSessions } from "@/lib/api";

export const dynamic = "force-dynamic";

/** Format compact FR : 8 400 000 -> « 8,4 M », 214 000 -> « 214 k ». */
const compact = new Intl.NumberFormat("fr-FR", {
  notation: "compact",
  maximumFractionDigits: 1,
});

export default async function SessionsDashboard() {
  let sessions: Awaited<ReturnType<typeof listSessions>>["items"] = [];
  let total = 0;
  let error: string | null = null;
  try {
    const page = await listSessions({ per_page: 200 });
    sessions = page.items;
    total = page.total;
  } catch (e) {
    error = e instanceof Error ? e.message : String(e);
  }

  // Enrichissement par session (gaspillage réel + série pour la sparkline).
  // Fetch en parallèle, tolérant aux erreurs (session non traitée -> null).
  const enrich = new Map<string, SessionEnrich>();
  await Promise.all(
    sessions
      .filter((s) => s.status === "processed")
      .map(async (s) => {
        try {
          const summary = await getCachedDashboardSummary(s.id);
          enrich.set(s.id, {
            wastePct: summary.waste?.waste_pct ?? null,
            timeline: summary.timeline ?? [],
          });
        } catch {
          enrich.set(s.id, { wastePct: null, timeline: [] });
        }
      }),
  );

  const totalHits = sessions.reduce((a, s) => a + (s.total_hits ?? 0), 0);
  const processing = sessions.filter((s) => s.status === "processing").length;
  const wasteVals = [...enrich.values()]
    .map((e) => e.wastePct)
    .filter((w): w is number => w != null);
  const wasteMoyen = wasteVals.length
    ? Math.round(wasteVals.reduce((a, w) => a + w, 0) / wasteVals.length)
    : null;

  return (
    <div className="mx-auto w-full max-w-[1240px] px-[30px] py-[26px]">
      {/* En-tête */}
      <div className="mb-5 flex items-end justify-between gap-4">
        <div>
          <h1 className="m-0 text-[20px] font-bold tracking-[-0.02em] text-text">
            Sessions
          </h1>
          <div className="mt-1 text-[12.5px] text-text-3">
            Analyses de logs par période — 30 derniers jours.
          </div>
        </div>
        <div className="flex gap-2">
          <Link
            href="/sessions/compare"
            className="whitespace-nowrap rounded-[7px] border border-line-2 bg-bg-2 px-[13px] py-[7px] text-[12.5px] font-semibold text-text-2 no-underline transition hover:bg-[#f6f8fb]"
          >
            Comparer
          </Link>
          <Link
            href="/upload"
            className="whitespace-nowrap rounded-[7px] bg-blue px-[13px] py-[7px] text-[12.5px] font-semibold text-white no-underline transition hover:brightness-110"
          >
            + Nouvelle session
          </Link>
        </div>
      </div>

      {/* KPIs */}
      <div className="mb-[18px] grid grid-cols-2 gap-3 md:grid-cols-4">
        <KpiTile
          label="Hits ingérés · 30 j"
          value={totalHits > 0 ? compact.format(totalHits) : "—"}
          hint={`${sessions.length} session${sessions.length > 1 ? "s" : ""}`}
          hintClass="text-text-5"
        />
        <KpiTile
          label="Sessions"
          value={String(total)}
          hint={processing > 0 ? `dont ${processing} en traitement` : "toutes traitées"}
          hintClass="text-text-5"
        />
        <KpiTile
          label="Alertes actives"
          value="—"
          hint="surveillance"
          hintClass="text-text-5"
        />
        <KpiTile
          label="Gaspillage moyen"
          value={wasteMoyen != null ? `${wasteMoyen} %` : "—"}
          valueClass={wasteMoyen != null && wasteMoyen > 20 ? "text-amber" : "text-text"}
          hint="du budget de crawl"
          hintClass="text-text-5"
        />
      </div>

      {error && (
        <div className="mb-[18px] rounded-r-md border-l-2 border-red bg-red/10 px-4 py-3">
          <div className="mb-1 text-[10px] font-bold uppercase tracking-[0.14em] text-red">
            Backend injoignable
          </div>
          <p className="ui-mono m-0 text-[13px] text-red/90">{error}</p>
        </div>
      )}

      {/* Tableau */}
      <div className="overflow-x-auto rounded-[10px] border border-line bg-bg-2">
        <div className="grid min-w-[900px] grid-cols-[minmax(220px,1fr)_96px_138px_92px_118px_92px_68px_120px] items-center gap-3 border-b border-line px-[18px] py-[9px] text-[10px] font-bold uppercase tracking-[0.08em] text-text-4">
          <div>Session</div>
          <div>Statut</div>
          <div>Période</div>
          <div className="text-right">Hits bots</div>
          <div className="text-right">Part Googlebot</div>
          <div className="text-right">Gaspillage</div>
          <div className="text-right">Santé</div>
          <div className="text-right">Activité 30 j</div>
        </div>

        {!error && sessions.length === 0 && (
          <div className="px-6 py-12 text-center">
            <p className="mb-4 text-[14px] text-text-3">
              Aucune session pour l&apos;instant.
            </p>
            <Link
              href="/upload"
              className="rounded-[7px] bg-blue px-4 py-2 text-[13px] font-semibold text-white no-underline hover:brightness-110"
            >
              + Créer la première
            </Link>
          </div>
        )}

        {sessions.map((s, i) => (
          <SessionsListRow
            key={s.id}
            session={s}
            enrich={enrich.get(s.id) ?? null}
            first={i === 0}
          />
        ))}
      </div>
    </div>
  );
}

function KpiTile({
  label,
  value,
  valueClass = "text-text",
  hint,
  hintClass,
}: {
  label: string;
  value: string;
  valueClass?: string;
  hint: string;
  hintClass: string;
}) {
  return (
    <div className="rounded-[10px] border border-line bg-bg-2 px-[15px] py-[13px]">
      <div className="text-[10px] font-bold uppercase tracking-[0.09em] text-text-4">
        {label}
      </div>
      <div className={`ui-mono mt-[5px] text-[21px] font-semibold ${valueClass}`}>
        {value}
      </div>
      <div className={`mt-0.5 text-[11px] ${hintClass}`}>{hint}</div>
    </div>
  );
}
