import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { BotCrawlTimeline } from "./BotCrawlTimeline";

const meta: Meta<typeof BotCrawlTimeline> = {
  title: "Charts/BotCrawlTimeline",
  component: BotCrawlTimeline,
};

export default meta;
type Story = StoryObj<typeof BotCrawlTimeline>;

const days = Array.from({ length: 30 }, (_, i) => {
  const d = new Date(2026, 3, i + 1);
  return d.toISOString().slice(0, 10);
});

const data = [
  {
    family: "googlebot",
    label: "Googlebot",
    points: days.map((day, i) => ({
      day,
      hits: 200 + Math.round(Math.sin(i / 4) * 80) + i * 3,
    })),
  },
  {
    family: "bingbot",
    label: "Bingbot",
    points: days.map((day, i) => ({
      day,
      hits: 50 + Math.round(Math.cos(i / 5) * 20),
    })),
  },
  {
    family: "gptbot",
    label: "GPTBot",
    points: days.map((day, i) => ({ day, hits: 40 + i * 2 })),
  },
  {
    family: "claudebot",
    label: "ClaudeBot",
    points: days.map((day, i) => ({
      day,
      hits: 20 + Math.round(Math.sin(i / 7) * 10),
    })),
  },
  {
    family: "perplexity",
    label: "Perplexity",
    points: days.map((day, i) => ({
      day,
      hits: 10 + Math.round(Math.cos(i / 3) * 5),
    })),
  },
];

export const FiveBots: Story = {
  render: () => <BotCrawlTimeline width={900} height={440} data={data} />,
};

export const TwoInitiallyVisible: Story = {
  render: () => (
    <BotCrawlTimeline
      width={900}
      height={440}
      data={data}
      initialFamilies={["googlebot", "gptbot"]}
    />
  ),
};

export const Empty: Story = {
  render: () => <BotCrawlTimeline width={900} height={440} data={[]} />,
};
