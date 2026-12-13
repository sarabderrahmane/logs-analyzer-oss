"use client";

/**
 * Phase B — Panneaux de croisement Crawl × Logs.
 *
 * Composants présents :
 * - CoverageKpis : 4 KPI URLs logs/crawl/sitemap.
 * - DepthVsBotChart : barres horizontales depth → URLs / hits.
 * - PagerankVsBotChart : barres bucket → hits + range pagerank.
 * - IndexabilityWasteTable : pages non-indexables hitées par bot.
 * - CrawlOrphansTable / LogOrphansTable : URLs vs crawl mismatch.
 *
 * Tous les widgets acceptent un `bot` (default "googlebot") et tombent
 * en `ChartEmptyHint` si l'endpoint répond vide (pas encore d'import).
 */

import { useState } from "react";

import { ChartEmptyHint } from "@/components/charts/ChartEmptyHint";
import {
  KpiCard,
  SectionCard,
  Select,
  Skeleton,
} from "@/components/ui";
import {
  useCanonicalWaste,
  useCrawlCoverage,
  useCrawlOrphans,
  useDepthVsBot,
  useIndexabilityWaste,
  useLogOrphans,
  usePagerankVsBot,
  type DepthBucket,
  type PagerankBucket,
} from "@/hooks/queries/useCrawlObserver";
import { cn } from "@/lib/cn";

const BOT_OPTIONS = [
  { value: "googlebot", label: "Googlebot" },
  { value: "bingbot", label: "Bingbot" },
  { value: "gptbot", label: "GPTBot" },
  { value: "claudebot", label: "ClaudeBot" },
  { value: "perplexitybot", label: "PerplexityBot" },
  { value: "all", label: "Tous bots" },
];

// ---------------------------------------------------------------------------
// Coverage KPIs
// ---------------------------------------------------------------------------

interface BotProp {
  sessionId: string;
  bot: string;
}

export function CoverageKpis({ sessionId, bot }: BotProp) {
  const { data, isLoading } = useCrawlCoverage(sessionId, { bot });
  if (isLoading || !data) {
    return (
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} className="h-[100px] rounded-lg" />
        ))}
      </div>
    );
  }
  const inBoth = data.in_both;
  const total = Math.max(
    1,
    data.in_logs_only + data.in_crawl_only + data.in_both,
  );
  const ratio = ((inBoth / total) * 100).toFixed(1);
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <KpiCard
        label="Logs ∩ Crawl"
        value={inBoth.toLocaleString("fr-FR")}
        tone="success"
        sublabel={`${ratio}% du total observable`}
      />
      <KpiCard
        label="Logs only"
        value={data.in_logs_only.toLocaleString("fr-FR")}
        tone="warning"
        sublabel="Vues bot, absentes du crawl"
      />
      <KpiCard
        label="Crawl only"
        value={data.in_crawl_only.toLocaleString("fr-FR")}
        tone="violet"
        sublabel="Crawlées, pas vues par le bot"
      />
      <KpiCard
        label="Sitemap"
        value={data.in_sitemap.toLocaleString("fr-FR")}
        tone="info"
        sublabel={`${data.in_all_three.toLocaleString("fr-FR")} dans logs+crawl+sitemap`}
      />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Depth × Bot
// ---------------------------------------------------------------------------

export function DepthVsBotChart({ sessionId, bot }: BotProp) {
  const { data, isLoading } = useDepthVsBot(sessionId, { bot });
  if (isLoading) return <Skeleton className="h-[240px] rounded-md" />;
  if (!data || data.length === 0) {
    return <ChartEmptyHint subject="La distribution profondeur × hits bot" />;
  }
  return <BucketBars rows={depthRows(data)} unit="hits" />;
}

function depthRows(rows: DepthBucket[]) {
  return rows
    .filter((r) => r.depth !== null)
    .map((r) => ({
      label: `Depth ${r.depth}`,
      urls: r.urls,
      hits: r.hits,
      avg: r.avg_hits_per_url,
    }));
}

// ---------------------------------------------------------------------------
// PageRank × Bot
// ---------------------------------------------------------------------------

export function PagerankVsBotChart({ sessionId, bot }: BotProp) {
  const { data, isLoading } = usePagerankVsBot(sessionId, {
    bot,
    buckets: 10,
  });
  if (isLoading) return <Skeleton className="h-[240px] rounded-md" />;
  if (!data || data.length === 0) {
    return <ChartEmptyHint subject="La distribution PageRank × hits bot" />;
  }
  return <BucketBars rows={pagerankRows(data)} unit="hits" />;
}

function pagerankRows(rows: PagerankBucket[]) {
  return rows.map((r) => {
    const min = r.pagerank_min ?? 0;
    const max = r.pagerank_max ?? 0;
    return {
      label: `PR ${min.toFixed(4)}–${max.toFixed(4)}`,
      urls: r.urls,
      hits: r.hits,
      avg: r.avg_hits_per_url,
    };
  });
}

// ---------------------------------------------------------------------------
// Generic horizontal bars
// ---------------------------------------------------------------------------

interface BucketRow {
  label: string;
  urls: number;
  hits: number;
  avg: number | null;
}

function BucketBars({ rows, unit }: { rows: BucketRow[]; unit: string }) {
  const max = Math.max(1, ...rows.map((r) => r.hits));
  return (
    <table className="w-full border-collapse" aria-label={`Distribution ${unit}`}>
      <thead className="sr-only">
        <tr>
          <th>Bucket</th>
          <th>URLs</th>
          <th>{unit}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => {
          const pct = (r.hits / max) * 100;
          return (
            <tr key={r.label} className="align-middle">
              <td className="w-[180px] py-1.5 pr-3 text-[12px] font-semibold text-text-2">
                {r.label}
                <span className="ml-2 font-mono text-[10px] text-text-4">
                  {r.urls.toLocaleString("fr-FR")} URLs
                </span>
              </td>
              <td className="py-1.5">
                <div className="relative h-7 overflow-hidden rounded-sm bg-bg-3">
                  <div
                    className="h-full bg-blue/70 transition-[width] duration-300"
                    style={{ width: `${pct}%` }}
                  />
                  <span className="absolute inset-y-0 left-2 flex items-center font-mono text-[11px] text-text">
                    {r.hits.toLocaleString("fr-FR")}
                  </span>
                </div>
              </td>
              <td className="w-[110px] py-1.5 pl-3 text-right font-mono text-[11px] text-text-4">
                {r.avg !== null ? `~${r.avg.toFixed(1)}/URL` : "—"}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

// ---------------------------------------------------------------------------
// Indexability Waste
// ---------------------------------------------------------------------------

export function IndexabilityWasteTable({ sessionId, bot }: BotProp) {
  const { data, isLoading } = useIndexabilityWaste(sessionId, { bot, limit: 50 });
  if (isLoading) return <Skeleton className="h-[200px] rounded-md" />;
  if (!data || data.length === 0) {
    return (
      <p className="rounded-md border border-line bg-bg/40 p-4 text-[12px] text-text-3">
        Aucune page non-indexable n'est crawlée par {bot} dans cette session.
      </p>
    );
  }
  return (
    <table className="w-full border-collapse text-left">
      <thead>
        <tr className="border-b border-line text-text-5">
          <Th>URL</Th>
          <Th align="right">Hits {bot}</Th>
          <Th>Status</Th>
          <Th>Raison</Th>
        </tr>
      </thead>
      <tbody>
        {data.map((r) => (
          <tr key={r.url} className="border-b border-line">
            <Td className="ui-mono max-w-0 overflow-hidden text-ellipsis whitespace-nowrap pr-3 text-[12px]">
              <span title={r.url}>{r.url}</span>
            </Td>
            <Td align="right" className="font-mono text-[12px] text-text-2">
              {r.hits.toLocaleString("fr-FR")}
            </Td>
            <Td className="font-mono text-[11px] text-text-3">
              {r.crawl_status ?? "—"}
            </Td>
            <Td className="text-[11px] text-text-3">
              {r.index_reason ?? "—"}
            </Td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// ---------------------------------------------------------------------------
// Canonical Waste
// ---------------------------------------------------------------------------

export function CanonicalWasteTable({ sessionId, bot }: BotProp) {
  const { data, isLoading } = useCanonicalWaste(sessionId, { bot, limit: 50 });
  if (isLoading) return <Skeleton className="h-[200px] rounded-md" />;
  if (!data || data.length === 0) {
    return (
      <p className="rounded-md border border-line bg-bg/40 p-4 text-[12px] text-text-3">
        Aucune page canonical non-self n'est crawlée par {bot} dans cette session.
      </p>
    );
  }
  return (
    <table className="w-full border-collapse text-left">
      <thead>
        <tr className="border-b border-line text-text-5">
          <Th>URL</Th>
          <Th>Canonical</Th>
          <Th align="right">Hits {bot}</Th>
        </tr>
      </thead>
      <tbody>
        {data.map((r) => (
          <tr key={r.url} className="border-b border-line">
            <Td className="ui-mono max-w-0 overflow-hidden text-ellipsis whitespace-nowrap pr-3 text-[12px]">
              <span title={r.url}>{r.url}</span>
            </Td>
            <Td className="ui-mono max-w-0 overflow-hidden text-ellipsis whitespace-nowrap pr-3 text-[11px] text-text-3">
              <span title={r.canonical ?? ""}>{r.canonical ?? "—"}</span>
            </Td>
            <Td align="right" className="font-mono text-[12px] text-text-2">
              {r.hits.toLocaleString("fr-FR")}
            </Td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// ---------------------------------------------------------------------------
// Orphans
// ---------------------------------------------------------------------------

export function CrawlOrphansTable({ sessionId, bot }: BotProp) {
  const { data, isLoading } = useCrawlOrphans(sessionId, { bot, limit: 50 });
  if (isLoading) return <Skeleton className="h-[200px] rounded-md" />;
  if (!data || data.length === 0) {
    return (
      <p className="rounded-md border border-line bg-bg/40 p-4 text-[12px] text-text-3">
        Aucune page crawlée n'est manquée par {bot}.
      </p>
    );
  }
  return (
    <table className="w-full border-collapse text-left">
      <thead>
        <tr className="border-b border-line text-text-5">
          <Th>URL</Th>
          <Th align="right">Depth</Th>
          <Th align="right">PageRank</Th>
          <Th>Indexable</Th>
        </tr>
      </thead>
      <tbody>
        {data.map((r) => (
          <tr key={r.url} className="border-b border-line">
            <Td className="ui-mono max-w-0 overflow-hidden text-ellipsis whitespace-nowrap pr-3 text-[12px]">
              <span title={r.url}>{r.url}</span>
            </Td>
            <Td align="right" className="font-mono text-[11px]">
              {r.depth ?? "—"}
            </Td>
            <Td align="right" className="font-mono text-[11px]">
              {r.pagerank !== null ? r.pagerank.toFixed(4) : "—"}
            </Td>
            <Td className="text-[11px]">
              {r.is_indexable === null ? "—" : r.is_indexable ? "✓" : "✗"}
            </Td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function LogOrphansTable({ sessionId, bot }: BotProp) {
  const { data, isLoading } = useLogOrphans(sessionId, { bot, limit: 50 });
  if (isLoading) return <Skeleton className="h-[200px] rounded-md" />;
  if (!data || data.length === 0) {
    return (
      <p className="rounded-md border border-line bg-bg/40 p-4 text-[12px] text-text-3">
        Toutes les URLs vues par {bot} sont présentes dans le crawl.
      </p>
    );
  }
  return (
    <table className="w-full border-collapse text-left">
      <thead>
        <tr className="border-b border-line text-text-5">
          <Th>URL path</Th>
          <Th align="right">Hits</Th>
          <Th align="right">Dernier hit</Th>
        </tr>
      </thead>
      <tbody>
        {data.map((r, i) => (
          <tr key={`${r.url_path}-${i}`} className="border-b border-line">
            <Td className="ui-mono max-w-0 overflow-hidden text-ellipsis whitespace-nowrap pr-3 text-[12px]">
              <span title={r.url_path ?? ""}>{r.url_path ?? "—"}</span>
              {r.url_query ? (
                <span className="text-text-4">?{r.url_query}</span>
              ) : null}
            </Td>
            <Td align="right" className="font-mono text-[12px] text-text-2">
              {r.hits.toLocaleString("fr-FR")}
            </Td>
            <Td align="right" className="font-mono text-[11px] text-text-4">
              {r.last_hit
                ? new Date(r.last_hit).toLocaleDateString("fr-FR", {
                    day: "2-digit",
                    month: "short",
                  })
                : "—"}
            </Td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// ---------------------------------------------------------------------------
// Page-level wrapper
// ---------------------------------------------------------------------------

export function CrawlVsLogsBoard({ sessionId }: { sessionId: string }) {
  const [bot, setBot] = useState("googlebot");
  return (
    <div className="flex flex-col gap-5">
      <div className="flex items-center gap-3">
        <span className="text-[11px] font-semibold uppercase tracking-[0.1em] text-text-4">
          Bot
        </span>
        <Select
          value={bot}
          onChange={(e) => setBot(e.target.value)}
          className="max-w-[200px]"
        >
          {BOT_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </Select>
      </div>

      <CoverageKpis sessionId={sessionId} bot={bot} />

      <div className="grid gap-5 lg:grid-cols-2">
        <SectionCard
          eyebrow="Profondeur"
          title="Depth × hits bot"
          description="Distribution des hits par niveau de profondeur du crawl."
        >
          <DepthVsBotChart sessionId={sessionId} bot={bot} />
        </SectionCard>
        <SectionCard
          eyebrow="Autorité interne"
          title="PageRank × hits bot"
          description="Buckets de PageRank (déciles approximés). Les hauts buckets devraient capter plus de hits."
        >
          <PagerankVsBotChart sessionId={sessionId} bot={bot} />
        </SectionCard>
      </div>

      <SectionCard
        eyebrow="Waste"
        title="Pages non-indexables hitées"
        description="Hits bot consommant le budget crawl sans valeur SEO (noindex, robots, etc.)."
      >
        <IndexabilityWasteTable sessionId={sessionId} bot={bot} />
      </SectionCard>

      <SectionCard
        eyebrow="Waste"
        title="Pages canonical non-self hitées"
        description="Le bot crawl la duplicate plutôt que la canonique cible."
      >
        <CanonicalWasteTable sessionId={sessionId} bot={bot} />
      </SectionCard>

      <div className="grid gap-5 lg:grid-cols-2">
        <SectionCard
          eyebrow="Mismatch"
          title="Crawl orphans"
          description="Pages présentes au crawl mais jamais vues par le bot."
        >
          <CrawlOrphansTable sessionId={sessionId} bot={bot} />
        </SectionCard>
        <SectionCard
          eyebrow="Mismatch"
          title="Log orphans"
          description="URLs vues dans les logs bot mais absentes du crawl."
        >
          <LogOrphansTable sessionId={sessionId} bot={bot} />
        </SectionCard>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Tiny helpers
// ---------------------------------------------------------------------------

function Th({
  children,
  align = "left",
}: {
  children: React.ReactNode;
  align?: "left" | "right";
}) {
  return (
    <th
      scope="col"
      className={cn(
        "py-2 text-[10px] font-bold uppercase tracking-[0.14em]",
        align === "right" && "text-right",
      )}
    >
      {children}
    </th>
  );
}

function Td({
  children,
  align = "left",
  className,
}: {
  children: React.ReactNode;
  align?: "left" | "right";
  className?: string;
}) {
  return (
    <td
      className={cn(
        "py-2",
        align === "right" && "text-right",
        className,
      )}
    >
      {children}
    </td>
  );
}
