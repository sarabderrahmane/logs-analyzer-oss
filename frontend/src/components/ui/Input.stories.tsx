import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { Input } from "./Input";

const meta = {
  title: "ui/Input",
  component: Input,
  args: { placeholder: "ex: shop.example.com — avril 2026" },
  parameters: { layout: "centered" },
} satisfies Meta<typeof Input>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};
export const Monospaced: Story = {
  args: { monospaced: true, placeholder: "https://example.fr" },
};
export const Error: Story = {
  args: { tone: "error", value: "invalid", placeholder: "must be a URL" },
};
export const Disabled: Story = { args: { disabled: true } };
