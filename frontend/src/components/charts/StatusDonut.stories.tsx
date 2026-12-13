import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { StatusDonut } from "./StatusDonut";

const meta: Meta<typeof StatusDonut> = {
  title: "Charts/StatusDonut",
  component: StatusDonut,
};

export default meta;
type Story = StoryObj<typeof StatusDonut>;

export const Healthy: Story = {
  args: {
    width: 300,
    height: 300,
    buckets: {
      "2xx": 4500,
      "3xx": 230,
      "4xx": 88,
      "5xx": 12,
      detail: {
        200: 4200,
        301: 180,
        302: 50,
        304: 300,
        404: 60,
        410: 28,
        500: 8,
        503: 4,
      },
    },
  },
};

export const ManyErrors: Story = {
  args: {
    width: 300,
    height: 300,
    buckets: {
      "2xx": 1200,
      "3xx": 540,
      "4xx": 1840,
      "5xx": 320,
      detail: {
        200: 1200,
        301: 400,
        302: 140,
        404: 1200,
        410: 400,
        429: 240,
        500: 220,
        502: 50,
        503: 50,
      },
    },
  },
};
