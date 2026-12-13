import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { StatusBadge } from "./StatusBadge";

const meta = {
  title: "ui/StatusBadge",
  component: StatusBadge,
  args: { children: "Status" },
  argTypes: {
    tone: {
      control: { type: "inline-radio" },
      options: ["success", "info", "accent", "warning", "danger", "neutral", "muted"],
    },
    dot: { control: "boolean" },
  },
  parameters: { layout: "centered" },
} satisfies Meta<typeof StatusBadge>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Success: Story = { args: { tone: "success", children: "Analysée" } };
export const Info: Story = { args: { tone: "info", children: "En cours" } };
export const Danger: Story = { args: { tone: "danger", children: "Échec" } };
export const Warning: Story = { args: { tone: "warning", children: "Attention" } };

export const WithDot: Story = {
  args: { tone: "info", dot: true, children: "live" },
};

export const AllTones: Story = {
  render: () => (
    <div className="flex flex-wrap gap-2">
      <StatusBadge tone="success">success</StatusBadge>
      <StatusBadge tone="info">info</StatusBadge>
      <StatusBadge tone="accent">accent</StatusBadge>
      <StatusBadge tone="warning">warning</StatusBadge>
      <StatusBadge tone="danger">danger</StatusBadge>
      <StatusBadge tone="neutral">neutral</StatusBadge>
      <StatusBadge tone="muted">muted</StatusBadge>
      <StatusBadge tone="info" dot>
        live
      </StatusBadge>
    </div>
  ),
};
