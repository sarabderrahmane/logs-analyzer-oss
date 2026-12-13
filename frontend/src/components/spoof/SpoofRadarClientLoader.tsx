"use client";

import dynamic from "next/dynamic";

import { Skeleton } from "@/components/ui";

const SpoofRadarClient = dynamic(
  () => import("./SpoofRadarClient").then((mod) => mod.SpoofRadarClient),
  {
    ssr: false,
    loading: () => <Skeleton className="h-[520px] rounded-md" />,
  },
);

export function SpoofRadarClientLoader({ sessionId }: { sessionId: string }) {
  return <SpoofRadarClient sessionId={sessionId} />;
}
