import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { TemplateTreemap, WasteLegend } from "./TemplateTreemap";

const meta: Meta<typeof TemplateTreemap> = {
  title: "Charts/TemplateTreemap",
  component: TemplateTreemap,
};

export default meta;
type Story = StoryObj<typeof TemplateTreemap>;

const demo = [
  { template: "/produit/{slug}", hits: 12000, waste: 0.05 },
  { template: "/categorie/{slug}", hits: 4000, waste: 0.4 },
  { template: "/blog/{year}/{slug}", hits: 2400, waste: 0.0 },
  { template: "/marque/{brand}", hits: 1800, waste: 0.3 },
  { template: "/search?q=*", hits: 1200, waste: 0.95 },
  { template: "/legacy/{old}", hits: 600, waste: 1.0 },
  { template: "/static/page-{n}", hits: 400, waste: 0.1 },
];

export const Default: Story = {
  render: () => (
    <div style={{ width: 800 }}>
      <WasteLegend />
      <div style={{ marginTop: 12 }}>
        <TemplateTreemap width={800} height={500} data={demo} />
      </div>
    </div>
  ),
};
