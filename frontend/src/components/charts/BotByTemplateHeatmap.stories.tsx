import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { BotByTemplateHeatmap } from "./BotByTemplateHeatmap";

const meta = {
  title: "charts/BotByTemplateHeatmap",
  component: BotByTemplateHeatmap,
  parameters: { layout: "padded" },
} satisfies Meta<typeof BotByTemplateHeatmap>;

export default meta;
type Story = StoryObj<typeof meta>;

const rows = [
  { bot_family: "googlebot" },
  { bot_family: "googlebot-mobile" },
  { bot_family: "bingbot" },
  { bot_family: "gptbot" },
  { bot_family: "chatgpt-user" },
  { bot_family: "claudebot" },
  { bot_family: "perplexitybot" },
  { bot_family: "ccbot" },
];
const cols = [
  { template: "/" },
  { template: "/produit/" },
  { template: "/categorie/" },
  { template: "/marque/" },
  { template: "/blog/" },
  { template: "/legacy/" },
];

const cells: { row_idx: number; col_idx: number; hits: number }[] = [];
for (let r = 0; r < rows.length; r++) {
  for (let c = 0; c < cols.length; c++) {
    let base = 0;
    if (r === 0 || r === 1) base = 200 + Math.random() * 8000;
    else if (r === 2) base = 100 + Math.random() * 1500;
    else if (r === 3 && c === 4) base = 1500;
    else if (r === 5 && c === 4) base = 800;
    else base = Math.random() * 200;
    cells.push({ row_idx: r, col_idx: c, hits: Math.round(base) });
  }
}

export const RealisticMix: Story = {
  args: { rows, cols, cells },
};

export const Empty: Story = {
  args: { rows: [], cols: [], cells: [] },
};
