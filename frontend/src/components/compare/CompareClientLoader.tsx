"use client";

import dynamic from "next/dynamic";

import { Skeleton } from "@/components/ui";

const CompareClient = dynamic(
  () => import("./CompareClient").then((mod) => mod.CompareClient),
  {
    ssr: false,
    loading: () => <Skeleton className="h-[520px] rounded-md" />,
  },
);

export function CompareClientLoader() {
  return <CompareClient />;
}
