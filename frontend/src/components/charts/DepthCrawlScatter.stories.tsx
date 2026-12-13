import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { DepthCrawlScatter } from "./DepthCrawlScatter";

const meta: Meta<typeof DepthCrawlScatter> = {
  title: "Charts/DepthCrawlScatter",
  component: DepthCrawlScatter,
};

export default meta;
type Story = StoryObj<typeof DepthCrawlScatter>;

const templates = ["/home", "/produit", "/categorie", "/blog", "/legacy"];
const sample = Array.from({ length: 250 }, (_, i) => ({
  url: `/path/${i}`,
  depth: Math.floor(Math.random() * 8),
  hits: Math.floor(Math.exp(Math.random() * Math.log(5000))) + 1,
  template: templates[i % templates.length]!,
  pagerank: Math.random(),
}));

export const Default: Story = {
  render: () => <DepthCrawlScatter width={800} height={500} points={sample} />,
};

const dense = Array.from({ length: 6000 }, (_, i) => ({
  url: `/path/${i}`,
  depth: Math.floor(Math.random() * 10),
  hits: Math.floor(Math.exp(Math.random() * Math.log(20000))) + 1,
  template: templates[i % templates.length]!,
}));

export const Dense: Story = {
  render: () => <DepthCrawlScatter width={800} height={500} points={dense} />,
};
