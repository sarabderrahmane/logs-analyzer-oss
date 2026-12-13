"use client";

/**
 * T-F-49 — Page /sessions/compare.
 *
 * 2 modes :
 *   - Compare 2 sessions (A vs B)
 *   - Compare 2 périodes d'une même session (A=session, periodA vs periodB)
 *
 * Toutes les vues : KPIs deltas, table par template, timeline overlaid,
 * URL diff (gagnées/perdues). Fallback gracieux si backend absent.
 */
import { useEffect, useMemo, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { DeltaKpiGrid } from "./DeltaKpiGrid";
import { DeltaTable } from "./DeltaTable";
import { OverlaidTimeline } from "./OverlaidTimeline";
import { PeriodPicker } from "./PeriodPicker";
import { SessionPicker } from "./SessionPicker";
import {
  isCompareUnavailable,
  useCompare,
} from "@/hooks/queries/useCompare";

type Mode = "sessions" | "periods";

const TABS: { key: Mode; label: string }[] = [
  { key: "sessions", label: "2 sessions" },
  { key: "periods", label: "2 périodes" },
];

function readMode(value: string | null): Mode {
  return value === "periods" ? "periods" : "sessions";
}

export function CompareClient() {
  const router = useRouter();
  const pathname = usePathname() ?? "/sessions/compare";
  const searchParams = useSearchParams();
  const [mode, setMode] = useState<Mode>(() => readMode(searchParams.get("mode")));
  const [sessionA, setSessionA] = useState(() => searchParams.get("a") ?? "");
  const [sessionB, setSessionB] = useState(() => searchParams.get("b") ?? "");
  const [periodA, setPeriodA] = useState(() => ({
    start: searchParams.get("a_from") ?? "",
    end: searchParams.get("a_to") ?? "",
  }));
  const [periodB, setPeriodB] = useState(() => ({
    start: searchParams.get("b_from") ?? "",
    end: searchParams.get("b_to") ?? "",
  }));

  useEffect(() => {
    const qs = new URLSearchParams();
    qs.set("mode", mode);
    if (sessionA) qs.set("a", sessionA);
    if (mode === "sessions") {
      if (sessionB) qs.set("b", sessionB);
    } else {
      if (periodA.start) qs.set("a_from", periodA.start);
      if (periodA.end) qs.set("a_to", periodA.end);
      if (periodB.start) qs.set("b_from", periodB.start);
      if (periodB.end) qs.set("b_to", periodB.end);
    }
    const next = `${pathname}?${qs.toString()}`;
    const current = `${pathname}?${searchParams.toString()}`;
    if (next !== current) router.replace(next, { scroll: false });
  }, [mode, pathname, periodA, periodB, router, searchParams, sessionA, sessionB]);

  const compareInput = useMemo(() => {
    if (mode === "sessions") {
      return { sessionA, sessionB };
    }
    return {
      sessionA,
      periodA:
        periodA.start && periodA.end ? `${periodA.start}_${periodA.end}` : "",
      periodB:
        periodB.start && periodB.end ? `${periodB.start}_${periodB.end}` : "",
    };
  }, [mode, sessionA, sessionB, periodA, periodB]);

  const { data, isLoading, isFetching } = useCompare(compareInput);

  const ready =
    mode === "sessions"
      ? Boolean(sessionA && sessionB && sessionA !== sessionB)
      : Boolean(
          sessionA && periodA.start && periodA.end && periodB.start && periodB.end,
        );

  return (
    <div className="flex flex-col gap-4">
      <div role="tablist" className="flex gap-1.5">
        {TABS.map((t) => {
          const active = mode === t.key;
          return (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setMode(t.key)}
              className={
                "whitespace-nowrap rounded-[7px] border px-3 py-[5px] text-[12px] font-semibold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue " +
                (active
                  ? "border-blue bg-blue text-white"
                  : "border-line-2 bg-bg-2 text-text-3 hover:bg-[#f6f8fb]")
              }
            >
              {t.label}
            </button>
          );
        })}
      </div>

      {mode === "sessions" ? (
        <div className="flex flex-wrap items-end gap-2.5">
          <SessionPicker
            label="A · référence"
            value={sessionA}
            onChange={setSessionA}
            excludeId={sessionB}
          />
          <span className="pb-2 text-[12px] text-text-5">vs</span>
          <SessionPicker
            label="B · à comparer"
            value={sessionB}
            onChange={setSessionB}
            excludeId={sessionA}
          />
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          <SessionPicker label="Session" value={sessionA} onChange={setSessionA} />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <PeriodPicker label="Période A" value={periodA} onChange={setPeriodA} />
            <PeriodPicker label="Période B" value={periodB} onChange={setPeriodB} />
          </div>
        </div>
      )}

      {!ready && (
        <p className="text-[13px] text-text-3">
          Sélectionnez {mode === "sessions" ? "deux sessions distinctes" : "une session et deux périodes"} pour démarrer la comparaison.
        </p>
      )}

      {ready && (isLoading || isFetching) && (
        <p className="text-[12px] italic text-text-3">Chargement…</p>
      )}

      {ready && data && isCompareUnavailable(data) && (
        <div className="rounded-md border border-line bg-bg-2 p-4 text-[13px] text-text-3">
          Impossible de charger cette comparaison avec les données actuelles.
          Vérifiez que les sessions sont traitées et que les périodes
          contiennent des logs.
        </div>
      )}

      {ready && data && !isCompareUnavailable(data) && (
        <>
          <section className="flex flex-col gap-3">
            <h2 className="text-[14px] font-bold text-text">KPIs (A vs B)</h2>
            <DeltaKpiGrid a={data.a} b={data.b} deltas={data.deltas} />
          </section>

          {(data.timeline_a || data.timeline_b) && (
            <section className="flex flex-col gap-3">
              <h2 className="text-[14px] font-bold text-text">
                Timeline overlaid
              </h2>
              <div className="rounded-md border border-line bg-bg-2 p-4">
                <OverlaidTimeline
                  a={data.timeline_a ?? []}
                  b={data.timeline_b ?? []}
                />
              </div>
            </section>
          )}

          {data.per_template && data.per_template.length > 0 && (
            <section className="flex flex-col gap-3">
              <h2 className="text-[14px] font-bold text-text">
                Par template
              </h2>
              <DeltaTable rows={data.per_template} />
            </section>
          )}

          {data.url_diff && (
            <section className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="rounded-md border border-line bg-bg-2 p-4">
                <h3 className="text-[13px] font-bold text-emerald">
                  URLs gagnées en B ({data.url_diff.won.length})
                </h3>
                <ul className="mt-2 max-h-64 overflow-y-auto font-mono text-[11px] text-text-2">
                  {data.url_diff.won.slice(0, 50).map((u) => (
                    <li key={`w-${u}`} className="truncate">
                      {u}
                    </li>
                  ))}
                </ul>
              </div>
              <div className="rounded-md border border-line bg-bg-2 p-4">
                <h3 className="text-[13px] font-bold text-red">
                  URLs perdues en B ({data.url_diff.lost.length})
                </h3>
                <ul className="mt-2 max-h-64 overflow-y-auto font-mono text-[11px] text-text-2">
                  {data.url_diff.lost.slice(0, 50).map((u) => (
                    <li key={`l-${u}`} className="truncate">
                      {u}
                    </li>
                  ))}
                </ul>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
