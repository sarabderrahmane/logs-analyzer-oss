"use client";

/**
 * T-F-39 — Treemap par template, taille = hits, couleur = waste %.
 *
 * @visx/hierarchy + d3-hierarchy. Hover tooltip détails. Click drill template.
 */
import { Group } from "@visx/group";
import { Treemap, hierarchy, treemapSquarify } from "@visx/hierarchy";
import { useTooltip } from "@visx/tooltip";

import { DIVERGING_WASTE } from "@/lib/charts/colors";

import { ChartTooltip, TooltipRow } from "./ChartTooltip";

export interface TemplateNode {
  template: string;
  hits: number;
  /** waste = 1 - indexable_share, in [0, 1] */
  waste: number;
}

interface TemplateTreemapProps {
  width: number;
  height: number;
  data: TemplateNode[];
  onTemplateClick?: (node: TemplateNode) => void;
}

function colorForWaste(waste: number): string {
  const t = Math.min(1, Math.max(0, waste));
  const stops = DIVERGING_WASTE;
  const idx = t * (stops.length - 1);
  const lo = Math.floor(idx);
  const hi = Math.min(lo + 1, stops.length - 1);
  return idx - lo < 0.5 ? stops[lo]! : stops[hi]!;
}

interface InternalNode {
  name: string;
  children?: InternalNode[];
  value?: number;
  data?: TemplateNode;
}

export function TemplateTreemap({
  width,
  height,
  data,
  onTemplateClick,
}: TemplateTreemapProps) {
  const tooltip = useTooltip<TemplateNode>();

  if (data.length === 0 || width <= 0 || height <= 0) {
    return (
      <div
        className="flex items-center justify-center text-[12px] italic text-text-3"
        style={{ width, height }}
      >
        Pas de templates à afficher.
      </div>
    );
  }

  const root: InternalNode = {
    name: "root",
    children: data.map((d) => ({ name: d.template, value: d.hits, data: d })),
  };
  const tree = hierarchy<InternalNode>(root)
    .sum((d) => d.value ?? 0)
    .sort((a, b) => (b.value ?? 0) - (a.value ?? 0));

  return (
    <div className="relative" style={{ width, height }}>
      <svg
        width={width}
        height={height}
        role="img"
        aria-label={`Treemap des templates, taille = hits, couleur = waste %, ${data.length} templates`}
      >
        <Treemap<InternalNode>
          root={tree}
          size={[width, height]}
          tile={treemapSquarify}
          paddingInner={1}
          paddingOuter={0}
          round
        >
          {(treemap) => (
            <Group>
              {treemap.descendants().map((node, i) => {
                if (node.depth !== 1 || !node.data.data) return null;
                const w = node.x1 - node.x0;
                const h = node.y1 - node.y0;
                if (w <= 0 || h <= 0) return null;
                const d = node.data.data;
                return (
                  <g
                    key={i}
                    transform={`translate(${node.x0}, ${node.y0})`}
                    onMouseMove={(e) => {
                      tooltip.showTooltip({
                        tooltipLeft: e.nativeEvent.offsetX,
                        tooltipTop: e.nativeEvent.offsetY,
                        tooltipData: d,
                      });
                    }}
                    onMouseLeave={() => tooltip.hideTooltip()}
                    onClick={() => onTemplateClick?.(d)}
                    className={onTemplateClick ? "cursor-pointer" : undefined}
                  >
                    <rect
                      width={w}
                      height={h}
                      fill={colorForWaste(d.waste)}
                      stroke="#FFFFFF"
                      strokeWidth={1}
                    />
                    {w > 60 && h > 24 && (
                      <text
                        x={6}
                        y={16}
                        fill="#0F172A"
                        fontSize="11"
                        fontWeight="700"
                        fontFamily="ui-monospace,monospace"
                      >
                        {d.template.length > 22
                          ? d.template.slice(0, 21) + "…"
                          : d.template}
                      </text>
                    )}
                    {w > 60 && h > 40 && (
                      <text
                        x={6}
                        y={32}
                        fill="#0F172A"
                        fontSize="10"
                        fontFamily="ui-monospace,monospace"
                      >
                        {d.hits.toLocaleString("fr-FR")} hits · {Math.round(d.waste * 100)}% waste
                      </text>
                    )}
                  </g>
                );
              })}
            </Group>
          )}
        </Treemap>

        {/* sr-only data table */}
        <foreignObject x={0} y={0} width={1} height={1}>
          <table className="sr-only">
            <caption>Treemap templates : taille en hits, waste %</caption>
            <thead>
              <tr>
                <th>Template</th>
                <th>Hits</th>
                <th>Waste %</th>
              </tr>
            </thead>
            <tbody>
              {data.map((d) => (
                <tr key={d.template}>
                  <td>{d.template}</td>
                  <td>{d.hits}</td>
                  <td>{Math.round(d.waste * 100)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </foreignObject>
      </svg>

      {tooltip.tooltipOpen && tooltip.tooltipData && (
        <ChartTooltip top={tooltip.tooltipTop} left={tooltip.tooltipLeft}>
          <div className="space-y-1">
            <div className="font-bold text-text">{tooltip.tooltipData.template}</div>
            <TooltipRow
              label="Hits"
              value={tooltip.tooltipData.hits.toLocaleString("fr-FR")}
            />
            <TooltipRow
              color={colorForWaste(tooltip.tooltipData.waste)}
              label="Waste"
              value={`${Math.round(tooltip.tooltipData.waste * 100)}%`}
            />
          </div>
        </ChartTooltip>
      )}
    </div>
  );
}

export function WasteLegend() {
  return (
    <div className="flex items-center gap-2 text-[11px] text-text-3">
      <span>Waste :</span>
      <div className="flex h-2.5 w-32 overflow-hidden rounded">
        {DIVERGING_WASTE.map((c, i) => (
          <div key={i} style={{ background: c }} className="flex-1" />
        ))}
      </div>
      <span className="font-mono text-text-4">0%</span>
      <span className="font-mono text-text-4 ml-auto">100%</span>
    </div>
  );
}
