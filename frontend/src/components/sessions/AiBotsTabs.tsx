"use client";

/**
 * T-F-43 — Page /sessions/[id]/ai-bots, 4 onglets (Coverage / Compliance /
 * Timeline / Spoof Radar). Chaque onglet consomme son endpoint et fallback
 * gracieux si Phase 3 backend pas encore livré.
 */
import { useState } from "react";

import { StackedAreaTimeline } from "@/components/charts/StackedAreaTimeline";
import {
  isUnavailable,
  useAiCompliance,
  useAiCoverage,
  useAiSpoofRadar,
  useAiTimeline,
  type ComplianceItem,
  type CoverageItem,
  type SpoofItem,
} from "@/hooks/queries/useAiBotsAnalytics";
import { cn } from "@/lib/cn";

interface Props {
  sessionId: string;
}

type Tab = "coverage" | "compliance" | "timeline" | "spoof";

const TABS: { key: Tab; label: string }[] = [
  { key: "coverage", label: "Coverage" },
  { key: "compliance", label: "Compliance" },
  { key: "timeline", label: "Timeline" },
  { key: "spoof", label: "Spoof Radar" },
];

function FallbackPanel() {
  return (
    <div className="rounded-md border border-line bg-bg-2 p-4 text-[13px] text-text-3">
      Endpoint pas encore disponible (Phase 3 backend en cours).
    </div>
  );
}

function CoveragePanel({ sessionId }: { sessionId: string }) {
  const { data, isLoading } = useAiCoverage(sessionId);
  if (isLoading) return <p className="text-[12px] italic text-text-3">Chargement…</p>;
  if (!data || isUnavailable(data)) return <FallbackPanel />;
  const items: CoverageItem[] = data.items ?? [];
  if (items.length === 0)
    return <p className="text-[13px] text-text-3">Aucun bot IA détecté.</p>;
  return (
    <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {items.map((it) => (
        <li
          key={it.bot}
          className="rounded-md border border-line bg-bg-2 p-4"
        >
          <div className="font-mono text-[13px] font-bold text-text">
            {it.bot}
          </div>
          <div className="mt-2 grid grid-cols-2 gap-2">
            <div>
              <div className="text-[10px] uppercase tracking-wider text-text-4">
                Hits
              </div>
              <div className="font-mono text-[16px] font-bold text-emerald">
                {it.hits.toLocaleString("fr-FR")}
              </div>
            </div>
            <div>
              <div className="text-[10px] uppercase tracking-wider text-text-4">
                URLs uniques
              </div>
              <div className="font-mono text-[16px] font-bold text-blue">
                {it.unique_urls.toLocaleString("fr-FR")}
              </div>
            </div>
          </div>
          {it.top_section && (
            <div className="mt-2 text-[11px] text-text-3">
              Top section :{" "}
              <span className="font-mono font-semibold">{it.top_section}</span>
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}

function CompliancePanel({ sessionId }: { sessionId: string }) {
  const { data, isLoading } = useAiCompliance(sessionId);
  if (isLoading) return <p className="text-[12px] italic text-text-3">Chargement…</p>;
  if (!data || isUnavailable(data)) return <FallbackPanel />;
  const items: ComplianceItem[] = data.items ?? [];
  if (items.length === 0)
    return (
      <p className="text-[13px] text-text-3">
        Pas de compliance data : aucun bot IA détecté ni robots.txt parsé.
      </p>
    );
  return (
    <table className="w-full text-[12px]">
      <thead>
        <tr className="border-b border-line text-left text-[10px] uppercase tracking-wider text-text-4">
          <th className="py-2">Bot</th>
          <th className="py-2">Robots.txt</th>
          <th className="py-2">Hits</th>
          <th className="py-2">Statut</th>
        </tr>
      </thead>
      <tbody>
        {items.map((it) => (
          <tr key={it.bot} className="border-b border-line/40">
            <td className="py-2 font-mono text-text">{it.bot}</td>
            <td className="py-2 font-mono text-text-2">{it.robots_directive}</td>
            <td className="py-2 font-mono text-text-2">
              {it.hits.toLocaleString("fr-FR")}
            </td>
            <td className="py-2">
              <span
                className={cn(
                  "rounded px-2 py-0.5 text-[10px] font-bold",
                  it.mismatch
                    ? "bg-red/20 text-red"
                    : "bg-emerald/20 text-emerald",
                )}
              >
                {it.mismatch ? "MISMATCH" : "OK"}
              </span>
              {it.detail && (
                <div className="mt-1 text-[10px] text-text-4">{it.detail}</div>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function TimelinePanel({ sessionId }: { sessionId: string }) {
  const { data, isLoading } = useAiTimeline(sessionId);
  if (isLoading) return <p className="text-[12px] italic text-text-3">Chargement…</p>;
  if (!data || isUnavailable(data)) return <FallbackPanel />;
  if (!data.series || data.series.length === 0)
    return (
      <p className="text-[13px] text-text-3">
        Pas de timeline IA disponible.
      </p>
    );

  // Pivot data: union of all days × series.
  const dayMap = new Map<string, Record<string, number>>();
  for (const s of data.series) {
    for (const p of s.points) {
      if (!dayMap.has(p.day)) dayMap.set(p.day, {});
      dayMap.get(p.day)![s.bot] = p.hits;
    }
  }
  const days = Array.from(dayMap.keys()).sort();
  const points = days.map((day) => ({
    day,
    values: dayMap.get(day) ?? {},
  }));
  const series = data.series.map((s) => ({ key: s.bot, label: s.bot }));

  return (
    <div className="rounded-md border border-line bg-bg-2 p-4">
      <StackedAreaTimeline
        width={900}
        height={400}
        points={points}
        series={series}
      />
    </div>
  );
}

function SpoofRadarPanel({ sessionId }: { sessionId: string }) {
  const { data, isLoading } = useAiSpoofRadar(sessionId);
  if (isLoading) return <p className="text-[12px] italic text-text-3">Chargement…</p>;
  if (!data || isUnavailable(data)) return <FallbackPanel />;
  const items: SpoofItem[] = data.items ?? [];
  if (items.length === 0)
    return (
      <p className="text-[13px] text-text-3">
        Aucune IP suspecte détectée. Bonne hygiène : tous les bots IA
        annoncés ont leur reverse DNS / IP range vérifiés.
      </p>
    );
  return (
    <table className="w-full text-[12px]">
      <thead>
        <tr className="border-b border-line text-left text-[10px] uppercase tracking-wider text-text-4">
          <th className="py-2">Bot annoncé</th>
          <th className="py-2">IP</th>
          <th className="py-2">Hits</th>
          <th className="py-2">Reverse DNS</th>
          <th className="py-2">Vérifié</th>
        </tr>
      </thead>
      <tbody>
        {items.map((it, i) => (
          <tr key={i} className="border-b border-line/40">
            <td className="py-2 font-mono text-text">{it.bot_claimed}</td>
            <td className="py-2 font-mono text-text-2">{it.ip}</td>
            <td className="py-2 font-mono text-text-2">
              {it.hits.toLocaleString("fr-FR")}
            </td>
            <td className="py-2 font-mono text-text-3">
              {it.reverse_dns ?? "—"}
            </td>
            <td className="py-2">
              <span
                className={cn(
                  "rounded px-2 py-0.5 text-[10px] font-bold",
                  it.verified
                    ? "bg-emerald/20 text-emerald"
                    : "bg-red/20 text-red",
                )}
              >
                {it.verified ? "VERIFIED" : "SPOOF"}
              </span>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function AiBotsTabs({ sessionId }: Props) {
  const [tab, setTab] = useState<Tab>("coverage");
  return (
    <div className="flex flex-col gap-4">
      <div role="tablist" className="flex gap-1 border-b border-line">
        {TABS.map((t) => {
          const active = tab === t.key;
          return (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setTab(t.key)}
              className={cn(
                "rounded-t-md px-3 py-2 text-[12px] font-semibold",
                "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue",
                active
                  ? "border-b-2 border-blue bg-bg-2 text-text"
                  : "border-b-2 border-transparent text-text-3 hover:text-text",
              )}
            >
              {t.label}
            </button>
          );
        })}
      </div>
      <div role="tabpanel" aria-label={tab}>
        {tab === "coverage" && <CoveragePanel sessionId={sessionId} />}
        {tab === "compliance" && <CompliancePanel sessionId={sessionId} />}
        {tab === "timeline" && <TimelinePanel sessionId={sessionId} />}
        {tab === "spoof" && <SpoofRadarPanel sessionId={sessionId} />}
      </div>
    </div>
  );
}
