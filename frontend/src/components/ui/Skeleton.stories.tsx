import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { Skeleton } from "./Skeleton";

const meta = {
  title: "ui/Skeleton",
  component: Skeleton,
  parameters: { layout: "padded" },
} satisfies Meta<typeof Skeleton>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Bar: Story = { args: { className: "h-8 w-64" } };
export const Card: Story = { args: { className: "h-[110px] w-[260px]" } };

export const ListPlaceholder: Story = {
  render: () => (
    <div className="grid gap-3">
      {[0, 1, 2, 3].map((i) => (
        <Skeleton key={i} className="h-[88px] w-[420px]" />
      ))}
    </div>
  ),
};
