"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";

import {
  installBrowserPerformanceObservers,
  installFetchProfiler,
  recordRouteChange,
} from "@/lib/performance/metrics";

export function PerformanceMonitor() {
  const pathname = usePathname() ?? "/";

  useEffect(() => {
    installFetchProfiler();
    installBrowserPerformanceObservers();
  }, []);

  useEffect(() => {
    recordRouteChange(pathname);
  }, [pathname]);

  return null;
}
