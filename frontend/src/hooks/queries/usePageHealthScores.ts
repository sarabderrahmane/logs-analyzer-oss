"use client";

import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/queryKeys";

export interface PageHealthRow {
  url_path: string;
  score: number;
  reasons: string[];
  template?: string | null;
  last_seen?: string | null;
}

export interface PageHealthScoresData {
  items: PageHealthRow[];
  total: number;
  page: number;
  per_page: number;
  unavailable?: boolean;
}

const KEY = "health-scores" as const;

const FALLBACK: PageHealthScoresData = {
  items: [],
  total: 0,
  page: 1,
  per_page: 50,
  unavailable: true,
};

export function usePageHealthScores(
  sessionId: string,
  opts: { page?: number; per_page?: number; sort?: "asc" | "desc" } = {},
) {
  const page = opts.page ?? 1;
  const perPage = opts.per_page ?? 50;
  const sort = opts.sort ?? "asc"; // worst first
  return useQuery<PageHealthScoresData>({
    queryKey: [
      ...queryKeys.sessions.detail(sessionId),
      KEY,
      { page, perPage, sort },
    ],
    queryFn: async () => {
      try {
        const url = `/api/v1/sessions/${encodeURIComponent(
          sessionId,
        )}/health-scores?page=${page}&per_page=${perPage}&sort=score:${sort}`;
        const res = await fetch(url, { cache: "no-store" });
        if (!res.ok) return FALLBACK;
        const json = (await res.json()) as Partial<PageHealthScoresData>;
        return {
          items: json.items ?? [],
          total: json.total ?? 0,
          page: json.page ?? page,
          per_page: json.per_page ?? perPage,
        };
      } catch {
        return FALLBACK;
      }
    },
    staleTime: 60_000,
    enabled: Boolean(sessionId),
  });
}
