import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import {
  DonutScore,
  HBarChart,
  Sparkline,
  StackedBar,
  TimelineChart,
} from "./charts";

/* ----------------------------------------------------------------------- */
/* DonutScore                                                               */
/* ----------------------------------------------------------------------- */

const donutMeta = {
  title: "charts/DonutScore",
  component: DonutScore,
  parameters: { layout: "centered" },
} satisfies Meta<typeof DonutScore>;

export default donutMeta;

type DonutStory = StoryObj<typeof donutMeta>;

export const GooglebotShare: DonutStory = {
  args: {
    value: 26,
    color: "#10B981",
    label: "5 580 hits",
    sublabel: "du trafic",
  },
};

export const Critical: DonutStory = {
  args: { value: 87, color: "#DC2626", label: "Saturation", sublabel: "stress index" },
};

/* ----------------------------------------------------------------------- */
/* HBarChart                                                                */
/* ----------------------------------------------------------------------- */

export const HBarChartBots: StoryObj = {
  name: "HBarChart — bots",
  render: () => (
    <div className="w-[640px]">
      <HBarChart
        bars={[
          {
            label: "Googlebot",
            sublabel: "5 580 vérifiés",
            value: 5580,
            color: "#10B981",
          },
          { label: "Bingbot", value: 1820, color: "#06B6D4" },
          {
            label: "GPTBot",
            sublabel: "180 vérifiés · 12 spoofs",
            value: 192,
            color: "#3B82F6",
          },
          { label: "ClaudeBot", value: 86, color: "#F59E0B" },
        ]}
      />
    </div>
  ),
};

/* ----------------------------------------------------------------------- */
/* StackedBar                                                               */
/* ----------------------------------------------------------------------- */

export const StackedBarWaste: StoryObj = {
  name: "StackedBar — waste",
  render: () => (
    <div className="w-[640px]">
      <StackedBar
        segments={[
          { label: "5xx", value: 50, color: "#DC2626" },
          { label: "4xx", value: 320, color: "#EA580C" },
          { label: "3xx", value: 880, color: "#CA8A04" },
          { label: "noindex", value: 200, color: "#737373" },
          { label: "params", value: 110, color: "#06B6D4" },
        ]}
      />
    </div>
  ),
};

/* ----------------------------------------------------------------------- */
/* TimelineChart                                                            */
/* ----------------------------------------------------------------------- */

export const TimelineHits: StoryObj = {
  name: "TimelineChart — Googlebot daily",
  render: () => (
    <div className="w-[720px]">
      <TimelineChart
        color="#10B981"
        points={Array.from({ length: 30 }).map((_, i) => ({
          day: `2026-04-${String(i + 1).padStart(2, "0")}`,
          hits: Math.round(80 + Math.sin(i / 3) * 30 + (i % 5 === 0 ? 50 : 0)),
        }))}
      />
    </div>
  ),
};

/* ----------------------------------------------------------------------- */
/* Sparkline                                                                */
/* ----------------------------------------------------------------------- */

export const SparklineBasic: StoryObj = {
  name: "Sparkline",
  render: () => (
    <Sparkline
      values={[3, 5, 4, 8, 12, 7, 9, 14, 11, 15]}
      color="#3B82F6"
      width={120}
      height={32}
    />
  ),
};
