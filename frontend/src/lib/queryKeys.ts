/**
 * T-F-12 / T-F-16 — Factory de queryKeys pour TanStack Query.
 *
 * Centralise toutes les clés du projet pour :
 *   - éviter les collisions ("session" vs "sessions" etc.)
 *   - faciliter l'invalidation ciblée
 *     `queryClient.invalidateQueries({ queryKey: queryKeys.sessions.list() })`
 *
 * Convention : chaque entité expose `all`, `lists()`, `list(filters)`,
 * `details()`, `detail(id)` et leurs sous-ressources.
 */

export const queryKeys = {
  sessions: {
    all: ["sessions"] as const,
    lists: () => [...queryKeys.sessions.all, "list"] as const,
    list: (filters?: Record<string, unknown>) =>
      [...queryKeys.sessions.lists(), filters ?? {}] as const,
    details: () => [...queryKeys.sessions.all, "detail"] as const,
    detail: (id: string) => [...queryKeys.sessions.details(), id] as const,
    stats: (id: string) => [...queryKeys.sessions.detail(id), "stats"] as const,
    bots: (id: string) => [...queryKeys.sessions.detail(id), "bots"] as const,
    waste: (id: string, bot?: string) =>
      [...queryKeys.sessions.detail(id), "waste", bot ?? "all"] as const,
    timeline: (id: string, bot?: string) =>
      [...queryKeys.sessions.detail(id), "timeline", bot ?? "all"] as const,
    frequency: (id: string) =>
      [...queryKeys.sessions.detail(id), "frequency"] as const,
    topUrls: (id: string, params?: Record<string, unknown>) =>
      [...queryKeys.sessions.detail(id), "top-urls", params ?? {}] as const,
    orphans: (id: string, params?: Record<string, unknown>) =>
      [...queryKeys.sessions.detail(id), "orphans", params ?? {}] as const,
    stale: (id: string, params?: Record<string, unknown>) =>
      [...queryKeys.sessions.detail(id), "stale", params ?? {}] as const,
    byTemplate: (id: string, params?: Record<string, unknown>) =>
      [...queryKeys.sessions.detail(id), "by-template", params ?? {}] as const,
    mobileFirst: (id: string) =>
      [...queryKeys.sessions.detail(id), "mobile-first"] as const,
    ttfb: (id: string) => [...queryKeys.sessions.detail(id), "ttfb"] as const,
    sampleHits: (id: string, params?: Record<string, unknown>) =>
      [...queryKeys.sessions.detail(id), "sample-hits", params ?? {}] as const,
  },
  jobs: {
    all: ["jobs"] as const,
    list: (filters?: Record<string, unknown>) =>
      [...queryKeys.jobs.all, "list", filters ?? {}] as const,
    detail: (id: string) => ["jobs", id] as const,
  },
} as const;
