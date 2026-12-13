"use client";

import dynamic from "next/dynamic";

import { Skeleton } from "@/components/ui";

const AiBotsTabs = dynamic(
  () => import("./AiBotsTabs").then((mod) => mod.AiBotsTabs),
  {
    ssr: false,
    loading: () => <Skeleton className="h-[420px] rounded-md" />,
  },
);

const BotByTemplateHeatmapPanel = dynamic(
  () =>
    import("./BotByTemplateHeatmapPanel").then(
      (mod) => mod.BotByTemplateHeatmapPanel,
    ),
  {
    ssr: false,
    loading: () => <Skeleton className="h-[280px] rounded-md" />,
  },
);

export function AiBotsTabsLoader({ sessionId }: { sessionId: string }) {
  return <AiBotsTabs sessionId={sessionId} />;
}

export function BotByTemplateHeatmapLoader({
  sessionId,
}: {
  sessionId: string;
}) {
  return <BotByTemplateHeatmapPanel sessionId={sessionId} />;
}
