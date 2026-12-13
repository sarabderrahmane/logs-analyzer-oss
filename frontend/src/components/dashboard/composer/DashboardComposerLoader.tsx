"use client";

import dynamic from "next/dynamic";

import { Skeleton } from "@/components/ui";

const DashboardComposer = dynamic(
  () =>
    import("./DashboardComposer").then((mod) => mod.DashboardComposer),
  {
    ssr: false,
    loading: () => <Skeleton className="h-[520px] rounded-md" />,
  },
);

export function DashboardComposerLoader({ sessionId }: { sessionId: string }) {
  return <DashboardComposer sessionId={sessionId} />;
}
