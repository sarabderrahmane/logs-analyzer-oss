import type { ColumnDef } from "@tanstack/react-table";
import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { DataTable } from "./DataTable";

interface Row {
  url: string;
  hits: number;
  template: string;
}

const columns: ColumnDef<Row, unknown>[] = [
  { accessorKey: "url", header: "URL" },
  { accessorKey: "template", header: "Template" },
  { accessorKey: "hits", header: "Hits" },
];

const meta = {
  title: "ui/DataTable",
  component: DataTable<Row>,
  parameters: { layout: "padded" },
} satisfies Meta<typeof DataTable<Row>>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Basic: Story = {
  args: {
    data: [
      { url: "/products/a", template: "PDP", hits: 1024 },
      { url: "/products/b", template: "PDP", hits: 512 },
      { url: "/categories/c", template: "PLP", hits: 256 },
    ],
    columns,
    ariaLabel: "Top URLs",
  },
};

export const Empty: Story = {
  args: {
    data: [] as Row[],
    columns,
    empty: "Aucune URL disponible",
    ariaLabel: "Top URLs",
  },
};

export const Virtualized10k: Story = {
  args: {
    data: Array.from({ length: 10000 }, (_, i) => ({
      url: `/u${i}`,
      template: i % 3 === 0 ? "PDP" : "PLP",
      hits: 10000 - i,
    })),
    columns,
    estimatedRowHeight: 32,
    maxHeight: 480,
    ariaLabel: "10k rows",
  },
};

/**
 * T-F-28 — DataTable v2 : multi-sort (shift+click), column pin, resize, hide.
 * Toolbar appears when `persistKey` is provided — preferences persist to
 * localStorage under `dt-prefs::<scope>::<tableKey>`.
 */
export const V2WithPersistence: Story = {
  args: {
    data: Array.from({ length: 50 }, (_, i) => ({
      url: `/products/${i}`,
      template: i % 3 === 0 ? "PDP" : "PLP",
      hits: Math.floor(Math.random() * 1000),
    })),
    columns,
    ariaLabel: "Top URLs (v2)",
    persistKey: { scope: "storybook", tableKey: "datatable-v2" },
  },
};
