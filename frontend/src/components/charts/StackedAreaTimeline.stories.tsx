import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { StackedAreaTimeline } from "./StackedAreaTimeline";

const meta: Meta<typeof StackedAreaTimeline> = {
  title: "Charts/StackedAreaTimeline",
  component: StackedAreaTimeline,
};

export default meta;
type Story = StoryObj<typeof StackedAreaTimeline>;

const days = Array.from({ length: 30 }, (_, i) => {
  const d = new Date(2026, 3, i + 1);
  return d.toISOString().slice(0, 10);
});

const byBot = days.map((day, i) => ({
  day,
  values: {
    googlebot: 200 + Math.round(Math.sin(i / 4) * 80) + i * 3,
    bingbot: 50 + Math.round(Math.cos(i / 5) * 20),
    gptbot: 40 + i * 2,
    claudebot: 20 + Math.round(Math.sin(i / 7) * 10),
    perplexity: 10 + Math.round(Math.cos(i / 3) * 5),
  },
}));

export const ByBot: Story = {
  render: () => (
    <StackedAreaTimeline
      width={800}
      height={400}
      points={byBot}
      series={[
        { key: "googlebot", label: "Googlebot" },
        { key: "bingbot", label: "Bingbot" },
        { key: "gptbot", label: "GPTBot" },
        { key: "claudebot", label: "ClaudeBot" },
        { key: "perplexity", label: "Perplexity" },
      ]}
    />
  ),
};
