"use client";

import dynamic from "next/dynamic";

import { Skeleton } from "@/components/ui";

const ExploreClient = dynamic(
  () => import("./ExploreClient").then((mod) => mod.ExploreClient),
  {
    ssr: false,
    loading: () => <Skeleton className="h-[640px] rounded-md" />,
  },
);

export function ExploreClientLoader({ sessionId }: { sessionId: string }) {
  return <ExploreClient sessionId={sessionId} />;
}
