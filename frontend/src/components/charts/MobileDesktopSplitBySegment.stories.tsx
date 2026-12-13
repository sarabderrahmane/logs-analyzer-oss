import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { MobileDesktopSplitBySegment } from "./MobileDesktopSplitBySegment";

const meta = {
  title: "charts/MobileDesktopSplitBySegment",
  component: MobileDesktopSplitBySegment,
  parameters: { layout: "padded" },
} satisfies Meta<typeof MobileDesktopSplitBySegment>;

export default meta;
type Story = StoryObj<typeof meta>;

export const HealthyMobileFirst: Story = {
  args: {
    animate: false,
    rows: [
      { template: "/produit/", mobile_hits: 8200, desktop_hits: 1800, total: 10000, mobile_pct: 82, desktop_pct: 18, warning: false },
      { template: "/categorie/", mobile_hits: 4500, desktop_hits: 1200, total: 5700, mobile_pct: 79, desktop_pct: 21, warning: false },
      { template: "/marque/", mobile_hits: 1100, desktop_hits: 300, total: 1400, mobile_pct: 78, desktop_pct: 22, warning: false },
    ],
  },
};

export const MixedWithLaggards: Story = {
  args: {
    animate: false,
    rows: [
      { template: "/produit/", mobile_hits: 8200, desktop_hits: 1800, total: 10000, mobile_pct: 82, desktop_pct: 18, warning: false },
      { template: "/categorie/", mobile_hits: 4500, desktop_hits: 1200, total: 5700, mobile_pct: 79, desktop_pct: 21, warning: false },
      { template: "/blog/", mobile_hits: 600, desktop_hits: 1400, total: 2000, mobile_pct: 30, desktop_pct: 70, warning: true },
      { template: "/legacy/", mobile_hits: 50, desktop_hits: 250, total: 300, mobile_pct: 17, desktop_pct: 83, warning: true },
    ],
  },
};

export const Empty: Story = {
  args: { rows: [] },
};
