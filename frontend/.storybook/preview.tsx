import type { Preview } from "@storybook/nextjs-vite";

import "../src/app/globals.css";

const preview: Preview = {
  parameters: {
    backgrounds: {
      default: "dark",
      values: [
        { name: "dark", value: "#070C18" },
        { name: "card", value: "#0B1220" },
      ],
    },
    layout: "padded",
    a11y: {
      // Échec si violation niveau AA
      config: {
        rules: [
          // Les charts SVG utilisent dégradés non mesurables par axe.
          { id: "color-contrast", reviewOnFail: true },
        ],
      },
    },
  },
};

export default preview;
