"use client";

/**
 * Ligne de la liste des sessions — refonte fidèle au design Claude Design.
 * Colonnes : Session · Statut · Période · Hits bots · Part Googlebot ·
 * Gaspillage · Santé · Activité 30 j (sparkline).
 *
 * Données réelles : label/url/statut/période/hits/part Googlebot depuis la
 * session, gaspillage + sparkline depuis le résumé (prop `enrich`). La
 * « Santé » n'a pas de source liste-niveau -> « — » (le design gère le null).
 */

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { HoverTipBox } from "@/components/charts/HoverTipBox";
import { StatusBadge } from "@/components/ui";
import { deleteSession, type Session, type TimelineRow } from "@/lib/api";

export interface SessionEnrich {
  wastePct: number | null;
  timeline: TimelineRow[];
}

const compact = new Intl.NumberFormat("fr-FR", {
  notation: "compact",
  maximumFractionDigits: 2,
});

const STATUS: Record<string, { label: string; tone: React.ComponentProps<typeof StatusBadge>["tone"] }> = {
  processed: { label: "TRAITÉE", tone: "success" },
  processing: { label: "EN COURS", tone: "accent" },
  created: { label: "CRÉÉE", tone: "neutral" },
  failed: { label: "ÉCHEC", tone: "danger" },
};

const shortDate = (v: string | null | undefined) =>
  v
    ? new Date(v).toLocaleDateString("fr-FR", { day: "2-digit", month: "short" })
    : null;

/** Sparkline interactive : survol → tooltip jour + hits (standard marché). */
function Sparkline({ timeline, up }: { timeline: TimelineRow[]; up: boolean }) {
  const pts = timeline.filter((t) => Number.isFinite(t.hits));
  const wrapRef = useRef<HTMLDivElement>(null);
  const [idx, setIdx] = useState<number | null>(null);
  if (pts.length < 2) return <span className="text-[11px] text-text-5">—</span>;

  const hits = pts.map((t) => t.hits);
  const min = Math.min(...hits);
  const max = Math.max(...hits);
  const span = max - min || 1;
  const coords = pts.map((t, i) => ({
    x: (i / (pts.length - 1)) * 104,
    y: 25 - ((t.hits - min) / span) * 23,
    ...t,
  }));
  const points = coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
  const active = idx != null ? coords[idx] : null;

  return (
    <div
      ref={wrapRef}
      onMouseMove={(e) => {
        e.stopPropagation();
        const rect = wrapRef.current?.getBoundingClientRect();
        if (!rect) return;
        const ratio = (e.clientX - rect.left) / rect.width;
        setIdx(
          Math.max(0, Math.min(coords.length - 1, Math.round(ratio * (coords.length - 1)))),
        );
      }}
      onMouseLeave={() => setIdx(null)}
      className="relative"
    >
      <svg width="104" height="26" viewBox="0 0 104 26" preserveAspectRatio="none">
        <polyline
          points={points}
          fill="none"
          stroke={up ? "var(--color-blue)" : "#C4CEDC"}
          strokeWidth="1.6"
        />
        {active && (
          <circle cx={active.x} cy={active.y} r="2.5" fill="var(--color-blue)" />
        )}
      </svg>
      {active && (
        <HoverTipBox x={active.x} y={active.y - 2}>
          <span className="text-text-3">
            {new Date(active.day).toLocaleDateString("fr-FR", {
              day: "numeric",
              month: "short",
            })}
          </span>{" "}
          <span className="ui-mono font-semibold text-text">
            {active.hits.toLocaleString("fr-FR")} hits
          </span>
        </HoverTipBox>
      )}
    </div>
  );
}

function healthTone(_score: number | null): { color: string; bg: string } {
  // Pas de score santé au niveau liste -> neutre.
  return { color: "text-text-4", bg: "bg-transparent" };
}

export function SessionsListRow({
  session: s,
  enrich,
  first,
}: {
  session: Session;
  enrich: SessionEnrich | null;
  first?: boolean;
}) {
  const router = useRouter();
  const [deleting, setDeleting] = useState(false);

  const meta = STATUS[s.status] ?? STATUS.created;
  const isProcessed = s.status === "processed";
  const gbPct =
    s.total_hits && s.total_hits > 0
      ? Math.round(((s.googlebot_hits ?? 0) / s.total_hits) * 100)
      : null;
  const waste = enrich?.wastePct ?? null;
  const wasteColor =
    waste == null
      ? "text-text-4"
      : waste > 25
        ? "text-red"
        : waste > 15
          ? "text-amber"
          : "text-emerald";
  const period =
    shortDate(s.window_start) && shortDate(s.window_end)
      ? `${shortDate(s.window_start)} → ${shortDate(s.window_end)}`
      : "—";
  const trendUp =
    enrich && enrich.timeline.length > 1
      ? enrich.timeline[enrich.timeline.length - 1].hits >= enrich.timeline[0].hits
      : false;
  const health = healthTone(null);

  async function handleDelete(e: React.MouseEvent) {
    e.stopPropagation();
    if (deleting) return;
    if (!confirm(`Supprimer la session « ${s.label} » ?\nCette action est définitive.`))
      return;
    setDeleting(true);
    try {
      await deleteSession(s.id);
      router.refresh();
    } catch {
      setDeleting(false);
    }
  }

  return (
    <div
      role={isProcessed ? "link" : undefined}
      tabIndex={isProcessed ? 0 : undefined}
      onClick={isProcessed ? () => router.push(`/sessions/${s.id}`) : undefined}
      onKeyDown={
        isProcessed
          ? (e) => {
              if (e.key === "Enter") router.push(`/sessions/${s.id}`);
            }
          : undefined
      }
      className={[
        "group relative grid grid-cols-[minmax(220px,1fr)_96px_138px_92px_118px_92px_68px_120px] items-center gap-3 px-[18px] py-[11px]",
        first ? "" : "border-t border-[#EEF2F6]",
        isProcessed
          ? "cursor-pointer hover:bg-[#f6f8fb] focus-visible:bg-[#f6f8fb] focus-visible:outline-none"
          : "opacity-70",
      ].join(" ")}
    >
      {/* Session */}
      <div className="min-w-0">
        <div className="truncate text-[13px] font-semibold text-text">
          {s.label}
        </div>
        <div className="ui-mono mt-px truncate text-[11px] text-text-4">
          {s.site_url}
        </div>
      </div>
      {/* Statut */}
      <div>
        <StatusBadge tone={meta.tone}>{meta.label}</StatusBadge>
      </div>
      {/* Période */}
      <div className="whitespace-nowrap text-[12px] text-text-3">{period}</div>
      {/* Hits bots */}
      <div className="ui-mono text-right text-[12.5px] font-semibold text-text">
        {s.total_hits != null ? compact.format(s.total_hits) : "—"}
      </div>
      {/* Part Googlebot */}
      <div className="ui-mono text-right text-[12.5px] text-emerald">
        {gbPct != null ? `${gbPct} %` : "—"}
      </div>
      {/* Gaspillage */}
      <div className={`ui-mono text-right text-[12.5px] font-semibold ${wasteColor}`}>
        {waste != null ? `${Math.round(waste)} %` : "—"}
      </div>
      {/* Santé */}
      <div className="text-right">
        <span
          className={`ui-mono inline-block min-w-[30px] rounded-[5px] px-1.5 py-0.5 text-center text-[11.5px] font-semibold ${health.color} ${health.bg}`}
        >
          —
        </span>
      </div>
      {/* Activité 30 j */}
      <div className="flex justify-end">
        {enrich && enrich.timeline.length > 1 ? (
          <Sparkline timeline={enrich.timeline} up={trendUp} />
        ) : (
          <span className="text-[11px] text-text-5">—</span>
        )}
      </div>

      {/* Action supprimer — révélée au survol, focusable. */}
      {isProcessed && (
        <button
          type="button"
          onClick={handleDelete}
          disabled={deleting}
          aria-label={`Supprimer la session ${s.label}`}
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded border border-line bg-bg-2 px-1.5 py-0.5 font-mono text-[10px] text-text-5 opacity-0 shadow-sm transition hover:border-red/60 hover:text-red focus-visible:opacity-100 group-hover:opacity-100"
        >
          {deleting ? "…" : "suppr."}
        </button>
      )}
    </div>
  );
}
