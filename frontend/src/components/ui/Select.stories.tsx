import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { Select } from "./Select";

const meta = {
  title: "ui/Select",
  component: Select,
  parameters: { layout: "centered" },
} satisfies Meta<typeof Select>;

export default meta;
type Story = StoryObj<typeof meta>;

export const BotFamilies: Story = {
  args: {
    "aria-label": "Filtrer par bot",
    children: (
      <>
        <option value="all">Tous les bots</option>
        <option value="googlebot">Googlebot</option>
        <option value="gptbot">GPTBot</option>
        <option value="claudebot">ClaudeBot</option>
        <option value="perplexitybot">PerplexityBot</option>
      </>
    ),
  },
};

export const Disabled: Story = {
  args: {
    "aria-label": "Disabled",
    disabled: true,
    children: <option>Aucun choix</option>,
  },
};
