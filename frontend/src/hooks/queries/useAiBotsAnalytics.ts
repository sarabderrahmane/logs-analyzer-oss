"use client";

/**
 * T-F-43 — Hooks IA bots analytics (Phase 3 backend).
 *
 * 4 endpoints :
 *   /ai-bots/coverage    — par bot IA : hits, unique_urls, top_sections
 *   /ai-bots/compliance  — robots.txt allow/disallow vs hits réels (mismatch flag)
 *   /ai-bots/timeline    — daily hits par bot IA
 *   /ai-bots/spoof-radar — IPs suspectes prétendant être un bot IA
 *
 * Si endpoint absent → { unavailable: true } pour fallback gracieux.
 */
import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";

export interface CoverageItem {
  bot: string;
  hits: number;
  unique_urls: number;
  top_section?: string | null;
}

export interface ComplianceItem {
  bot: string;
  robots_directive: "allow" | "disallow" | "unspecified";
  hits: number;
  mismatch: boolean;
  detail?: string;
}

export interface TimelineSeries {
  bot: string;
  points: { day: string; hits: number }[];
}

export interface SpoofItem {
  bot_claimed: string;
  ip: string;
  hits: number;
  reverse_dns: string | null;
  verified: boolean;
}

interface Unavailable {
  unavailable: true;
}

async function fetchJson<T>(url: string, signal?: AbortSignal): Promise<T | Unavailable> {
  try {
    const res = await fetch(url, { signal, cache: "no-store" });
    if (!res.ok) return { unavailable: true };
    return (await res.json()) as T;
  } catch {
    return { unavailable: true };
  }
}

export function useAiCoverage(sessionId: string) {
  return useQuery<{ items: CoverageItem[] } | Unavailable>({
    queryKey: [...queryKeys.sessions.detail(sessionId), "ai-coverage"],
    queryFn: ({ signal }) =>
      fetchJson(`/api/v1/sessions/${sessionId}/ai-bots/coverage`, signal),
    enabled: Boolean(sessionId),
    staleTime: 60_000,
    retry: false,
  });
}

export function useAiCompliance(sessionId: string) {
  return useQuery<{ items: ComplianceItem[] } | Unavailable>({
    queryKey: [...queryKeys.sessions.detail(sessionId), "ai-compliance"],
    queryFn: ({ signal }) =>
      fetchJson(`/api/v1/sessions/${sessionId}/ai-bots/compliance`, signal),
    enabled: Boolean(sessionId),
    staleTime: 60_000,
    retry: false,
  });
}

export function useAiTimeline(sessionId: string) {
  return useQuery<{ series: TimelineSeries[] } | Unavailable>({
    queryKey: [...queryKeys.sessions.detail(sessionId), "ai-timeline"],
    queryFn: ({ signal }) =>
      fetchJson(`/api/v1/sessions/${sessionId}/ai-bots/timeline`, signal),
    enabled: Boolean(sessionId),
    staleTime: 60_000,
    retry: false,
  });
}

export function useAiSpoofRadar(sessionId: string) {
  return useQuery<{ items: SpoofItem[] } | Unavailable>({
    queryKey: [...queryKeys.sessions.detail(sessionId), "ai-spoof"],
    queryFn: ({ signal }) =>
      fetchJson(`/api/v1/sessions/${sessionId}/ai-bots/spoof-radar`, signal),
    enabled: Boolean(sessionId),
    staleTime: 60_000,
    retry: false,
  });
}

export function isUnavailable<T>(d: T | Unavailable | undefined): d is Unavailable {
  return Boolean(d && typeof d === "object" && "unavailable" in d);
}
