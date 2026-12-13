import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { ChartContainer } from "./ChartContainer";
import { CrawlHeatmap } from "./CrawlHeatmap";

const meta: Meta<typeof CrawlHeatmap> = {
  title: "Charts/CrawlHeatmap",
  component: CrawlHeatmap,
};

export default meta;
type Story = StoryObj<typeof CrawlHeatmap>;

function makeRows(n: number, days: string[]) {
  return Array.from({ length: n }, (_, i) => ({
    key: `/url-${i}`,
    label: `/category/page-${i}`,
    values: days.map(() => Math.floor(Math.random() * 100)),
  }));
}

const days30 = Array.from({ length: 30 }, (_, i) => {
  const d = new Date(2026, 3, i + 1);
  return d.toISOString().slice(0, 10);
});

export const Standard: Story = {
  render: () => (
    <div style={{ width: 800 }}>
      <ChartContainer height={500}>
        {({ width, height }) => (
          <CrawlHeatmap
            width={width}
            height={height}
            days={days30}
            rows={makeRows(20, days30)}
            max={100}
          />
        )}
      </ChartContainer>
    </div>
  ),
};

export const Dense: Story = {
  render: () => (
    <div style={{ width: 1000 }}>
      <ChartContainer height={800}>
        {({ width, height }) => (
          <CrawlHeatmap
            width={width}
            height={height}
            days={days30}
            rows={makeRows(50, days30)}
            max={150}
          />
        )}
      </ChartContainer>
    </div>
  ),
};

export const Empty: Story = {
  render: () => (
    <CrawlHeatmap width={500} height={200} days={[]} rows={[]} max={0} />
  ),
};
