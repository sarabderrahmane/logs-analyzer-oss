import type { StorybookConfig } from "@storybook/nextjs-vite";

/**
 * T-F-11 — Storybook 10 + Vite (Next.js 15 / React 19).
 *
 * Stories collocated next to source files (`*.stories.tsx`).
 * a11y addon vérifie chaque story contre WCAG 2 AA en panel.
 */
const config: StorybookConfig = {
  stories: [
    "../src/**/*.stories.@(ts|tsx|mdx)",
  ],
  addons: ["@storybook/addon-a11y"],
  framework: {
    name: "@storybook/nextjs-vite",
    options: {},
  },
};

export default config;
