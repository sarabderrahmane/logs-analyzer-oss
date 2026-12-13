import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { AccentLine, SectionCard } from "./SectionCard";
import { Button } from "./Button";

const meta = {
  title: "ui/SectionCard",
  component: SectionCard,
  parameters: { layout: "padded" },
} satisfies Meta<typeof SectionCard>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Plain: Story = {
  args: {
    title: "Sessions enregistrées",
    children: <p className="text-text-3 text-[13px]">Le contenu va ici.</p>,
  },
};

export const WithEyebrow: Story = {
  args: {
    eyebrow: "Archives",
    title: "Sessions enregistrées",
    description: "3 sessions · last 30 days",
    children: <p className="text-text-3 text-[13px]">Le contenu va ici.</p>,
  },
};

export const WithAction: Story = {
  args: {
    title: "Top URLs",
    description: "25 URLs les plus crawlées",
    action: <Button size="sm" variant="ghost">Exporter CSV</Button>,
    children: <p className="text-text-3 text-[13px]">Table ici.</p>,
  },
};

export const WithAccent: Story = {
  args: {
    title: "Budget crawl Googlebot",
    description: "Détection du gaspillage",
    accent: <AccentLine tone="danger" />,
    children: (
      <p className="text-text-3 text-[13px]">
        25% du budget gaspillé sur 4xx/5xx/3xx.
      </p>
    ),
  },
};
