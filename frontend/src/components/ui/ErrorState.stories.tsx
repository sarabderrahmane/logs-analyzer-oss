import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { ErrorState } from "./ErrorState";

const meta = {
  title: "ui/ErrorState",
  component: ErrorState,
  parameters: { layout: "padded" },
} satisfies Meta<typeof ErrorState>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  args: { onRetry: () => undefined },
};

export const WithDetails: Story = {
  args: {
    title: "Backend injoignable",
    description: "Le backend FastAPI ne répond pas sur :8990.",
    details: "Error: connect ECONNREFUSED 127.0.0.1:8990\n  at TCPConnectWrap...",
    onRetry: () => undefined,
  },
};

export const WithoutRetry: Story = {
  args: {
    title: "Session introuvable",
    description: "Cette session a été supprimée ou n'a jamais existé.",
  },
};
