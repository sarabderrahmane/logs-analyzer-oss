import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { KpiCard } from "./KpiCard";

const meta = {
  title: "ui/KpiCard",
  component: KpiCard,
  args: {
    label: "Hits",
    value: "21 930",
    sublabel: "ingérés",
  },
  argTypes: {
    tone: {
      control: { type: "inline-radio" },
      options: ["info", "success", "accent", "warning", "danger", "violet", "muted"],
    },
    size: { control: { type: "inline-radio" }, options: ["md", "lg"] },
  },
  parameters: { layout: "centered" },
} satisfies Meta<typeof KpiCard>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Info: Story = { args: { tone: "info" } };
export const Success: Story = {
  args: { tone: "success", label: "Googlebot", value: "5 580", sublabel: "26%" },
};
export const Danger: Story = {
  args: {
    tone: "danger",
    label: "Spoofs",
    value: "12",
    sublabel: "UA usurpée",
  },
};
export const WithDelta: Story = {
  args: { tone: "info", delta: 12, sublabel: "vs semaine dernière" },
};
export const NegativeDelta: Story = {
  args: { tone: "danger", delta: -8, sublabel: "vs semaine dernière" },
};

export const Grid: Story = {
  render: () => (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <KpiCard label="Sessions" value="3" tone="info" />
      <KpiCard label="Hits cumulés" value="65 790" tone="muted" />
      <KpiCard
        label="Googlebot"
        value="16 740"
        sublabel="25.4%"
        tone="success"
      />
      <KpiCard label="Bots IA" value="960" sublabel="1.5%" tone="violet" />
    </div>
  ),
};
