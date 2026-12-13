import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { Button } from "./Button";

const meta = {
  title: "ui/Button",
  component: Button,
  args: { children: "Cliquer" },
  argTypes: {
    variant: {
      control: { type: "inline-radio" },
      options: ["primary", "ghost", "danger", "subtle"],
    },
    size: {
      control: { type: "inline-radio" },
      options: ["sm", "md", "lg", "icon"],
    },
  },
  parameters: { layout: "centered" },
} satisfies Meta<typeof Button>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Primary: Story = { args: { variant: "primary" } };
export const Ghost: Story = { args: { variant: "ghost" } };
export const Danger: Story = { args: { variant: "danger" } };
export const Subtle: Story = { args: { variant: "subtle" } };

export const Small: Story = { args: { size: "sm" } };
export const Large: Story = { args: { size: "lg" } };

export const Disabled: Story = { args: { disabled: true } };

export const AllVariants: Story = {
  render: () => (
    <div className="flex flex-wrap items-center gap-3">
      <Button variant="primary">Primary</Button>
      <Button variant="ghost">Ghost</Button>
      <Button variant="danger">Danger</Button>
      <Button variant="subtle">Subtle</Button>
      <Button disabled>Disabled</Button>
    </div>
  ),
};
