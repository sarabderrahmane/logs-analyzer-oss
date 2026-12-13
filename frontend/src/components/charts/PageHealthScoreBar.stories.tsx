import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { PageHealthScoreBar } from "./PageHealthScoreBar";

const meta = {
  title: "charts/PageHealthScoreBar",
  component: PageHealthScoreBar,
  parameters: { layout: "centered" },
} satisfies Meta<typeof PageHealthScoreBar>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Healthy: Story = {
  args: {
    score: 92,
    reasons: ["crawled-recently", "no-errors", "indexable", "active-seo", "in-sitemap"],
  },
};

export const Warning: Story = {
  args: { score: 55, reasons: ["crawled-recently", "indexable"] },
};

export const Critical: Story = {
  args: { score: 22, reasons: ["no-errors"] },
};

export const NoReasons: Story = {
  args: { score: 65 },
};
