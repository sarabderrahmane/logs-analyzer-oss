"use client";

/**
 * F5-01 — Panel client wrappant `BotCrawlTimeline` avec :
 *   - hook React Query useCrawlByBotTimeline
 *   - input multi-tag pour ajouter / enlever des bots
 *   - état loading / empty / fallback
 */
import dynamic from "next/dynamic";
import { useMemo, useState } from "react";

import type { BotSeries } from "@/components/charts/BotCrawlTimeline";
import { ChartContainer } from "@/components/charts/ChartContainer";
import { ChartEmptyHint } from "@/components/charts/ChartEmptyHint";
import { Button } from "@/components/ui";
import { useCrawlByBotTimeline } from "@/hooks/queries/useCrawlByBotTimeline";

// Le brush + d3-shape pèsent ~50KB → on isole le composant viz côté client.
const BotCrawlTimeline = dynamic(
  () =>
    import("@/components/charts/BotCrawlTimeline").then(
      (m) => m.BotCrawlTimeline,
    ),
  {
    ssr: false,
    loading: () => (
      <p className="text-[12px] italic text-text-3">Chargement du graphe…</p>
    ),
  },
);

interface Props {
  sessionId: string;
}

const PRESETS: { id: string; label: string; families: string[] }[] = [
  {
    id: "default",
    label: "Search engines + IA",
    families: ["googlebot", "bingbot", "gptbot", "claudebot", "perplexity"],
  },
  {
    id: "search",
    label: "Search engines",
    families: ["googlebot", "bingbot", "yandexbot", "baiduspider", "duckduckbot", "applebot"],
  },
  {
    id: "ai",
    label: "Crawlers IA",
    families: ["gptbot", "claudebot", "perplexity", "ccbot", "bytespider", "anthropic-ai"],
  },
  {
    id: "seo",
    label: "Outils SEO",
    families: ["semrushbot", "ahrefsbot"],
  },
];

export function BotCrawlTimelinePanel({ sessionId }: Props) {
  const [families, setFamilies] = useState<string[]>(PRESETS[0]!.families);
  const [draft, setDraft] = useState("");
  const [brushRange, setBrushRange] = useState<{ from: string; to: string } | null>(
    null,
  );

  const { data, isLoading, isError } = useCrawlByBotTimeline(sessionId, { families });

  const series = useMemo<BotSeries[]>(() => data ?? [], [data]);

  const addFamily = (f: string) => {
    const norm = f.trim().toLowerCase();
    if (!norm) return;
    setFamilies((prev) => (prev.includes(norm) ? prev : [...prev, norm]));
    setDraft("");
  };

  const removeFamily = (f: string) => {
    setFamilies((prev) => prev.filter((x) => x !== f));
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2 text-[12px]">
        <span className="text-text-3">Presets :</span>
        {PRESETS.map((p) => (
          <Button
            key={p.id}
            type="button"
            variant="subtle"
            size="sm"
            onClick={() => setFamilies(p.families)}
          >
            {p.label}
          </Button>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[12px] text-text-3">Bots actifs :</span>
        {families.map((f) => (
          <span
            key={f}
            className="inline-flex items-center gap-1 rounded border border-line bg-bg-2 px-2 py-1 font-mono text-[11px] text-text"
          >
            {f}
            <button
              type="button"
              onClick={() => removeFamily(f)}
              aria-label={`Retirer ${f}`}
              className="ml-1 text-text-3 hover:text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue"
            >
              ×
            </button>
          </span>
        ))}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            addFamily(draft);
          }}
          className="flex items-center gap-2"
        >
          <input
            type="text"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="ex: applebot"
            aria-label="Ajouter un bot"
            className="rounded border border-line bg-bg-2 px-2 py-1 font-mono text-[11px] text-text placeholder:text-text-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue"
          />
          <Button type="submit" size="sm" variant="subtle">
            Ajouter
          </Button>
        </form>
      </div>

      {brushRange && (
        <div className="rounded border border-line bg-bg-2 px-3 py-2 text-[12px] text-text-3">
          Période zoomée :{" "}
          <span className="font-mono text-text">
            {brushRange.from} → {brushRange.to}
          </span>
          <button
            type="button"
            onClick={() => setBrushRange(null)}
            className="ml-3 text-text-3 underline hover:text-text"
          >
            Reset
          </button>
        </div>
      )}

      {isLoading ? (
        <p className="text-[12px] italic text-text-3">Chargement…</p>
      ) : isError ? (
        <ChartEmptyHint subject="La timeline crawl par bot" />
      ) : series.length === 0 ? (
        <div className="rounded-md border border-line bg-bg-2 p-4 text-[13px] text-text-3">
          Aucune donnée pour les bots sélectionnés.
        </div>
      ) : (
        <ChartContainer height={460} ariaLabel="Crawl par bot — timeline">
          {({ width, height }) => (
            <BotCrawlTimeline
              width={width}
              height={height}
              data={series}
              onBrush={setBrushRange}
            />
          )}
        </ChartContainer>
      )}
    </div>
  );
}
