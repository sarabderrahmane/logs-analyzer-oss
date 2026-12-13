"use client";

/**
 * T-F-37 — Sankey Status → Template → Bot family.
 *
 * @visx/sankey est volumineux mais on l'utilise via @visx/sankey + d3-sankey.
 * On garde l'implem simple : 3 colonnes de noeuds, links pré-calculés.
 *
 * Top-N par niveau : max 10 templates, max 5 bot families ; le reste = "Other".
 */
import { Group } from "@visx/group";
import {
  sankey as makeSankey,
  sankeyLinkHorizontal,
} from "@visx/sankey";
import { useTooltip } from "@visx/tooltip";
import { useMemo, useState } from "react";

import { categoricalColor, statusColor } from "@/lib/charts/colors";

import { ChartTooltip, TooltipRow } from "./ChartTooltip";

export interface SankeyTriple {
  /** ex: 200 / 301 / 404 */
  status: number;
  template: string;
  /** ex: googlebot, gptbot, perplexity */
  bot: string;
  count: number;
}

interface CrawlSankeyProps {
  width: number;
  height: number;
  data: SankeyTriple[];
  maxTemplates?: number;
  maxBots?: number;
  onNodeClick?: (level: "status" | "template" | "bot", value: string) => void;
}

interface SankeyNode {
  id: string;
  level: "status" | "template" | "bot";
  label: string;
  value: number;
}

interface SankeyLink {
  source: number;
  target: number;
  value: number;
  meta: { from: string; to: string };
}

function bucketStatus(s: number): string {
  return `${Math.floor(s / 100)}xx`;
}

function topN<T>(items: T[], n: number, value: (i: T) => number): { kept: T[]; other: T[] } {
  const sorted = [...items].sort((a, b) => value(b) - value(a));
  return { kept: sorted.slice(0, n), other: sorted.slice(n) };
}

export function CrawlSankey({
  width,
  height,
  data,
  maxTemplates = 10,
  maxBots = 5,
  onNodeClick,
}: CrawlSankeyProps) {
  const [hoverLink, setHoverLink] = useState<number | null>(null);
  const tooltip = useTooltip<SankeyLink>();

  const graph = useMemo(() => {
    if (data.length === 0) return null;

    // Aggregate per level
    const statusTotals = new Map<string, number>();
    const templateTotals = new Map<string, number>();
    const botTotals = new Map<string, number>();
    for (const d of data) {
      const s = bucketStatus(d.status);
      statusTotals.set(s, (statusTotals.get(s) ?? 0) + d.count);
      templateTotals.set(d.template, (templateTotals.get(d.template) ?? 0) + d.count);
      botTotals.set(d.bot, (botTotals.get(d.bot) ?? 0) + d.count);
    }

    // Top-N templates / bots
    const tplArr = Array.from(templateTotals.entries()).map(([k, v]) => ({ k, v }));
    const botArr = Array.from(botTotals.entries()).map(([k, v]) => ({ k, v }));
    const { kept: keptTpl, other: otherTpl } = topN(tplArr, maxTemplates, (x) => x.v);
    const { kept: keptBot, other: otherBot } = topN(botArr, maxBots, (x) => x.v);
    const tplSet = new Set(keptTpl.map((x) => x.k));
    const botSet = new Set(keptBot.map((x) => x.k));
    const tplOtherTotal = otherTpl.reduce((s, x) => s + x.v, 0);
    const botOtherTotal = otherBot.reduce((s, x) => s + x.v, 0);

    // Build nodes
    const nodes: SankeyNode[] = [];
    const idx = new Map<string, number>();
    const addNode = (level: SankeyNode["level"], label: string) => {
      const id = `${level}:${label}`;
      if (idx.has(id)) return idx.get(id)!;
      idx.set(id, nodes.length);
      nodes.push({ id, level, label, value: 0 });
      return idx.get(id)!;
    };

    // Status nodes : ordered 2xx, 3xx, 4xx, 5xx
    ["2xx", "3xx", "4xx", "5xx"].forEach((s) => {
      if (statusTotals.has(s)) addNode("status", s);
    });
    keptTpl.forEach((t) => addNode("template", t.k));
    if (tplOtherTotal > 0) addNode("template", "Other");
    keptBot.forEach((b) => addNode("bot", b.k));
    if (botOtherTotal > 0) addNode("bot", "Other");

    // Links — aggregate (status, template) and (template, bot)
    const linkAB = new Map<string, number>();
    const linkBC = new Map<string, number>();
    for (const d of data) {
      const s = bucketStatus(d.status);
      const t = tplSet.has(d.template) ? d.template : "Other";
      const b = botSet.has(d.bot) ? d.bot : "Other";
      const kAB = `${s}|${t}`;
      const kBC = `${t}|${b}`;
      linkAB.set(kAB, (linkAB.get(kAB) ?? 0) + d.count);
      linkBC.set(kBC, (linkBC.get(kBC) ?? 0) + d.count);
    }

    const links: SankeyLink[] = [];
    for (const [k, v] of linkAB) {
      const [from, to] = k.split("|") as [string, string];
      const fromI = idx.get(`status:${from}`);
      const toI = idx.get(`template:${to}`);
      if (fromI === undefined || toI === undefined) continue;
      links.push({ source: fromI, target: toI, value: v, meta: { from, to } });
    }
    for (const [k, v] of linkBC) {
      const [from, to] = k.split("|") as [string, string];
      const fromI = idx.get(`template:${from}`);
      const toI = idx.get(`bot:${to}`);
      if (fromI === undefined || toI === undefined) continue;
      links.push({ source: fromI, target: toI, value: v, meta: { from, to } });
    }

    return { nodes, links };
  }, [data, maxTemplates, maxBots]);

  if (!graph || width <= 0 || height <= 0) {
    return (
      <div
        className="flex items-center justify-center text-[12px] italic text-text-3"
        style={{ width, height }}
      >
        Pas de données Sankey.
      </div>
    );
  }

  const sankeyGen = makeSankey<SankeyNode, SankeyLink>()
    .nodeWidth(14)
    .nodePadding(8)
    .extent([
      [4, 6],
      [width - 4, height - 6],
    ]);

  const { nodes: sNodes, links: sLinks } = sankeyGen({
    nodes: graph.nodes.map((n) => ({ ...n })),
    links: graph.links.map((l) => ({ ...l })),
  });
  const totalFlow = graph.links.reduce((s, l) => s + l.value, 0) || 1;

  return (
    <div className="relative" style={{ width, height }}>
      <svg
        width={width}
        height={height}
        role="img"
        aria-label={`Sankey Status → Template → Bot, ${graph.links.length} liens`}
      >
        <Group>
          {sLinks.map((link, i) => {
            const path = sankeyLinkHorizontal()(link);
            const active = hoverLink === i;
            return (
              <path
                key={i}
                d={path ?? undefined}
                fill="none"
                stroke="#3B82F6"
                strokeOpacity={active ? 0.7 : 0.25}
                strokeWidth={Math.max(1, link.width ?? 0)}
                onMouseMove={(e) => {
                  setHoverLink(i);
                  tooltip.showTooltip({
                    tooltipLeft: e.nativeEvent.offsetX,
                    tooltipTop: e.nativeEvent.offsetY,
                    tooltipData: link as unknown as SankeyLink,
                  });
                }}
                onMouseLeave={() => {
                  setHoverLink(null);
                  tooltip.hideTooltip();
                }}
              />
            );
          })}
          {sNodes.map((node, i) => {
            const x0 = node.x0 ?? 0;
            const x1 = node.x1 ?? 0;
            const y0 = node.y0 ?? 0;
            const y1 = node.y1 ?? 0;
            const w = x1 - x0;
            const h = y1 - y0;
            const color =
              node.level === "status"
                ? statusColor(parseInt(node.label[0]!, 10) * 100)
                : categoricalColor(i);
            return (
              <g
                key={node.id}
                transform={`translate(${x0}, ${y0})`}
                onClick={() => onNodeClick?.(node.level, node.label)}
                className={onNodeClick ? "cursor-pointer" : undefined}
              >
                <rect
                  width={w}
                  height={h}
                  fill={color}
                  stroke="#FFFFFF"
                  strokeWidth={1}
                />
                <text
                  x={node.level === "bot" ? -6 : w + 6}
                  y={h / 2 + 4}
                  textAnchor={node.level === "bot" ? "end" : "start"}
                  fontSize="11"
                  fill="#5B6B82"
                  fontFamily="ui-monospace,monospace"
                >
                  {node.label}
                </text>
              </g>
            );
          })}
        </Group>
        {/* sr-only */}
        <foreignObject x={0} y={0} width={1} height={1}>
          <table className="sr-only">
            <caption>Sankey crawl flow</caption>
            <thead>
              <tr>
                <th>From</th>
                <th>To</th>
                <th>Count</th>
              </tr>
            </thead>
            <tbody>
              {graph.links.map((l, i) => (
                <tr key={i}>
                  <td>{l.meta.from}</td>
                  <td>{l.meta.to}</td>
                  <td>{l.value}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </foreignObject>
      </svg>
      {tooltip.tooltipOpen && tooltip.tooltipData && (
        <ChartTooltip top={tooltip.tooltipTop} left={tooltip.tooltipLeft}>
          <div className="space-y-1">
            <div className="font-bold text-text">
              {tooltip.tooltipData.meta.from} → {tooltip.tooltipData.meta.to}
            </div>
            <TooltipRow
              label="Hits"
              value={tooltip.tooltipData.value.toLocaleString("fr-FR")}
            />
            <TooltipRow
              label="Part"
              value={`${((tooltip.tooltipData.value / totalFlow) * 100).toFixed(1)}%`}
            />
          </div>
        </ChartTooltip>
      )}
    </div>
  );
}
