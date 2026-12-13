"use client";

/**
 * Phase G — Hooks pour les dashboards serveur (persistence + share token).
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

export interface ServerDashboard {
  id: string;
  project_id: string | null;
  session_id: string | null;
  name: string;
  slug: string | null;
  layout: Record<string, unknown>;
  share_token: string | null;
  created_by: string | null;
  created_at: string;
  updated_at: string;
}

export interface DashboardShareInfo {
  id: string;
  share_token: string | null;
  share_url: string | null;
}

interface Unavailable {
  unavailable: true;
}

async function fetchJson<T>(
  url: string,
  init?: RequestInit,
): Promise<T | Unavailable> {
  try {
    const res = await fetch(url, { cache: "no-store", ...init });
    if (!res.ok) return { unavailable: true };
    if (res.status === 204) return {} as T;
    return (await res.json()) as T;
  } catch {
    return { unavailable: true };
  }
}

async function fetchJsonStrict<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, { cache: "no-store", ...init });
  if (!res.ok) {
    throw new Error(`${res.status} ${url}: ${await res.text()}`);
  }
  if (res.status === 204) return {} as T;
  return (await res.json()) as T;
}

export function isUnavailable<T>(
  d: T | Unavailable | undefined,
): d is Unavailable {
  return Boolean(d && typeof d === "object" && "unavailable" in d);
}

export function useServerDashboards(opts: { sessionId?: string } = {}) {
  const params = new URLSearchParams();
  if (opts.sessionId) params.set("session_id", opts.sessionId);
  const qs = params.toString();
  return useQuery<{ items: ServerDashboard[] } | Unavailable>({
    queryKey: ["server-dashboards", opts.sessionId ?? "all"],
    queryFn: () =>
      fetchJson<{ items: ServerDashboard[] }>(
        `/api/v1/dashboards${qs ? `?${qs}` : ""}`,
      ),
    staleTime: 30_000,
    retry: false,
  });
}

export interface CreateDashboardArgs {
  name: string;
  layout: Record<string, unknown>;
  session_id?: string | null;
  project_id?: string | null;
}

export function useCreateServerDashboard() {
  const qc = useQueryClient();
  return useMutation<ServerDashboard, Error, CreateDashboardArgs>({
    mutationFn: (body) =>
      fetchJsonStrict<ServerDashboard>("/api/v1/dashboards", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["server-dashboards"] });
    },
  });
}

export function useUpdateServerDashboard(id: string) {
  const qc = useQueryClient();
  return useMutation<
    ServerDashboard,
    Error,
    { name?: string; layout?: Record<string, unknown> }
  >({
    mutationFn: (body) =>
      fetchJsonStrict<ServerDashboard>(`/api/v1/dashboards/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["server-dashboards"] });
    },
  });
}

export function useDeleteServerDashboard() {
  const qc = useQueryClient();
  return useMutation<unknown, Error, string>({
    mutationFn: (id) =>
      fetchJsonStrict(`/api/v1/dashboards/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["server-dashboards"] });
    },
  });
}

export function useRotateShareToken() {
  const qc = useQueryClient();
  return useMutation<DashboardShareInfo, Error, string>({
    mutationFn: (id) =>
      fetchJsonStrict<DashboardShareInfo>(`/api/v1/dashboards/${id}/share`, {
        method: "POST",
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["server-dashboards"] });
    },
  });
}

export function useRevokeShareToken() {
  const qc = useQueryClient();
  return useMutation<DashboardShareInfo, Error, string>({
    mutationFn: (id) =>
      fetchJsonStrict<DashboardShareInfo>(`/api/v1/dashboards/${id}/share`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["server-dashboards"] });
    },
  });
}
