import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { DaysSinceCrawlHistogram } from "./DaysSinceCrawlHistogram";

const meta = {
  title: "charts/DaysSinceCrawlHistogram",
  component: DaysSinceCrawlHistogram,
  parameters: { layout: "padded" },
} satisfies Meta<typeof DaysSinceCrawlHistogram>;

export default meta;
type Story = StoryObj<typeof meta>;

export const HealthyDistribution: Story = {
  args: {
    buckets: [
      { label: "Aujourd'hui", count: 4500, danger: false },
      { label: "1-7 jours", count: 3200, danger: false },
      { label: "8-30 jours", count: 1500, danger: false },
      { label: "31-60 jours", count: 400, danger: false },
      { label: "61-130 jours", count: 80, danger: false },
      { label: ">130 jours", count: 0, danger: true },
    ],
    total: 9680,
    animate: false,
  },
};

export const AtRisk: Story = {
  args: {
    buckets: [
      { label: "Aujourd'hui", count: 800, danger: false },
      { label: "1-7 jours", count: 1200, danger: false },
      { label: "8-30 jours", count: 1000, danger: false },
      { label: "31-60 jours", count: 600, danger: false },
      { label: "61-130 jours", count: 400, danger: false },
      { label: ">130 jours", count: 240, danger: true },
    ],
    total: 4240,
    desindexationLink: "/sessions/xyz/desindexation-risk",
    animate: false,
  },
};

export const Empty: Story = {
  args: {
    buckets: [
      { label: "Aujourd'hui", count: 0, danger: false },
      { label: "1-7 jours", count: 0, danger: false },
      { label: "8-30 jours", count: 0, danger: false },
      { label: "31-60 jours", count: 0, danger: false },
      { label: "61-130 jours", count: 0, danger: false },
      { label: ">130 jours", count: 0, danger: true },
    ],
    total: 0,
  },
};
