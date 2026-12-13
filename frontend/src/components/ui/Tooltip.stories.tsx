import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { Tooltip } from "./Tooltip";
import { Button } from "./Button";

const meta = {
  title: "ui/Tooltip",
  component: Tooltip,
  parameters: { layout: "centered" },
} satisfies Meta<typeof Tooltip>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  args: {
    content: "Identifiant interne de la session",
    children: <Button variant="ghost">hover me</Button>,
  },
};

export const Side: Story = {
  args: {
    side: "right",
    content: "Side: right",
    children: <Button variant="subtle">→</Button>,
  },
};
