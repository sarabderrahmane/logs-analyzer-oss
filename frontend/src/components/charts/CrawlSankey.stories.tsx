import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { CrawlSankey } from "./CrawlSankey";

const meta: Meta<typeof CrawlSankey> = {
  title: "Charts/CrawlSankey",
  component: CrawlSankey,
};

export default meta;
type Story = StoryObj<typeof CrawlSankey>;

const demo = [
  { status: 200, template: "/produit", bot: "googlebot", count: 4500 },
  { status: 200, template: "/categorie", bot: "googlebot", count: 1200 },
  { status: 200, template: "/blog", bot: "googlebot", count: 800 },
  { status: 301, template: "/categorie", bot: "googlebot", count: 240 },
  { status: 301, template: "/legacy", bot: "googlebot", count: 180 },
  { status: 404, template: "/legacy", bot: "googlebot", count: 600 },
  { status: 404, template: "/search", bot: "bingbot", count: 90 },
  { status: 200, template: "/produit", bot: "bingbot", count: 350 },
  { status: 200, template: "/blog", bot: "gptbot", count: 220 },
  { status: 200, template: "/produit", bot: "claudebot", count: 110 },
  { status: 500, template: "/api", bot: "googlebot", count: 30 },
];

export const Default: Story = {
  render: () => <CrawlSankey width={800} height={500} data={demo} />,
};
