import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { CrawlRatioByTemplate } from "./CrawlRatioByTemplate";

const meta = {
  title: "charts/CrawlRatioByTemplate",
  component: CrawlRatioByTemplate,
  parameters: { layout: "padded" },
} satisfies Meta<typeof CrawlRatioByTemplate>;

export default meta;
type Story = StoryObj<typeof meta>;

export const MixedRatios: Story = {
  args: {
    animate: false,
    rows: [
      { template: "/produit/", total_urls_known: 12000, urls_crawled: 11200, ratio_crawled: 0.93, hits_googlebot: 95000 },
      { template: "/categorie/", total_urls_known: 2000, urls_crawled: 1400, ratio_crawled: 0.7, hits_googlebot: 18000 },
      { template: "/marque/", total_urls_known: 800, urls_crawled: 320, ratio_crawled: 0.4, hits_googlebot: 1800 },
      { template: "/blog/", total_urls_known: 1500, urls_crawled: 420, ratio_crawled: 0.28, hits_googlebot: 950 },
      { template: "/legacy/", total_urls_known: 4000, urls_crawled: 250, ratio_crawled: 0.06, hits_googlebot: 320 },
    ],
  },
};

export const Empty: Story = {
  args: { rows: [] },
};
