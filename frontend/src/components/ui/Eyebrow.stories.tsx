import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { Eyebrow } from "./Eyebrow";

const meta = {
  title: "ui/Eyebrow",
  component: Eyebrow,
  args: { children: "Tableau de bord" },
  argTypes: {
    tone: {
      control: { type: "inline-radio" },
      options: ["info", "accent", "muted", "violet", "warning"],
    },
    size: { control: { type: "inline-radio" }, options: ["sm", "md"] },
    withDot: { control: "boolean" },
  },
  parameters: { layout: "centered" },
} satisfies Meta<typeof Eyebrow>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};
export const WithDot: Story = { args: { withDot: true, tone: "info" } };
export const Warning: Story = { args: { tone: "warning", children: "Beta" } };
