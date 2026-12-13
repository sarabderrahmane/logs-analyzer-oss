import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { StatusCodeMatrix } from "./StatusCodeMatrix";

const meta = {
  title: "charts/StatusCodeMatrix",
  component: StatusCodeMatrix,
  parameters: { layout: "padded" },
} satisfies Meta<typeof StatusCodeMatrix>;

export default meta;
type Story = StoryObj<typeof meta>;

const days = Array.from({ length: 14 }, (_, i) => {
  const d = new Date(2026, 3, 17 + i);
  return d.toISOString().slice(0, 10);
});
const codes = ["200", "301", "302", "304", "404", "410", "500", "503"];

function buildCells(): { day: string; code: string; count: number }[] {
  const cells: { day: string; code: string; count: number }[] = [];
  for (const day of days) {
    for (const code of codes) {
      let base = 0;
      if (code === "200") base = 800 + Math.random() * 400;
      else if (code === "301") base = 50 + Math.random() * 30;
      else if (code === "404") base = 20 + Math.random() * 10;
      else if (code === "500") base = day.endsWith("28") ? 120 : 5;
      else base = Math.random() * 8;
      cells.push({ day, code, count: Math.round(base) });
    }
  }
  return cells;
}

export const TwoWeeks: Story = {
  args: {
    days,
    codes,
    cells: buildCells(),
  },
};

export const Empty: Story = {
  args: { days: [], codes: [], cells: [] },
};
