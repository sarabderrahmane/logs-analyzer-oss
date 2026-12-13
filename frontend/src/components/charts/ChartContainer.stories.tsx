import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { ChartContainer } from "./ChartContainer";

const meta: Meta<typeof ChartContainer> = {
  title: "Charts/ChartContainer",
  component: ChartContainer,
};

export default meta;

type Story = StoryObj<typeof ChartContainer>;

export const FixedHeight: Story = {
  args: {
    height: 200,
    ariaLabel: "Demo chart container",
    children: ({ width, height }) => (
      <svg width={width} height={height}>
        <rect width={width} height={height} fill="#1E293B" />
        <text x={20} y={30} fill="#F1F5F9" fontSize="12">
          {Math.round(width)} × {Math.round(height)}
        </text>
      </svg>
    ),
  },
};

export const Ratio16x9: Story = {
  args: {
    ratio: 16 / 9,
    ariaLabel: "Demo 16:9 ratio",
    children: ({ width, height }) => (
      <svg width={width} height={height}>
        <rect width={width} height={height} fill="#0F172A" />
        <text x={20} y={30} fill="#F1F5F9" fontSize="12">
          {Math.round(width)} × {Math.round(height)} (16:9)
        </text>
      </svg>
    ),
  },
};

export const Ratio4x3: Story = {
  args: {
    ratio: 4 / 3,
    ariaLabel: "Demo 4:3 ratio",
    children: ({ width, height }) => (
      <svg width={width} height={height}>
        <rect width={width} height={height} fill="#0B1220" />
        <text x={20} y={30} fill="#F1F5F9" fontSize="12">
          {Math.round(width)} × {Math.round(height)} (4:3)
        </text>
      </svg>
    ),
  },
};
