import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { DiscoveryFunnel } from "./DiscoveryFunnel";

const meta = {
  title: "charts/DiscoveryFunnel",
  component: DiscoveryFunnel,
  parameters: { layout: "padded" },
} satisfies Meta<typeof DiscoveryFunnel>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Discovery5Stages: Story = {
  args: {
    stages: [
      { name: "in_sitemap", count: 12000, dropoff_pct_from_previous: null },
      { name: "crawled_by_googlebot", count: 9500, dropoff_pct_from_previous: 20.83 },
      { name: "indexable", count: 8800, dropoff_pct_from_previous: 7.37 },
      { name: "responded_2xx", count: 8500, dropoff_pct_from_previous: 3.41 },
      { name: "active_seo", count: 4200, dropoff_pct_from_previous: 50.59 },
    ],
  },
};

export const ActiveInactive3Stages: Story = {
  args: {
    stages: [
      { name: "crawled", count: 9500, dropoff_pct_from_previous: null },
      { name: "with_2xx", count: 8500, dropoff_pct_from_previous: 10.5 },
      { name: "with_seo_referer", count: 4200, dropoff_pct_from_previous: 50.6 },
    ],
  },
};

export const PartialWithWarning: Story = {
  args: {
    stages: [
      { name: "in_sitemap", count: 0, dropoff_pct_from_previous: null },
      { name: "crawled_by_googlebot", count: 9500, dropoff_pct_from_previous: null },
      { name: "indexable", count: 8800, dropoff_pct_from_previous: 7.37 },
    ],
    warning:
      "Sitemap non encore importé pour cette session — étape 1 indisponible.",
  },
};

export const Empty: Story = {
  args: { stages: [] },
};
