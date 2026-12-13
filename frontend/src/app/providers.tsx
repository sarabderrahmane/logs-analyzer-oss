"use client";

/**
 * T-F-12 — Providers globaux côté client.
 *
 * Pour l'instant : TanStack Query (QueryClientProvider). Sera étendu en
 * Phase 1 / 2 avec :
 *   - Toast provider (notifications upload/ingest done)
 *   - Theme provider si on ajoute un toggle light
 *   - Global error boundary (Sentry-like)
 *
 * `QueryClient` est créé dans un `useState` lazy-init pour garantir
 * UNE instance par tab (et pas une par render). Critère officiel docs
 * TanStack pour Next.js App Router.
 */

import { useState, type ReactNode } from "react";
import {
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query";
import { NuqsAdapter } from "nuqs/adapters/next/app";

import { PerformanceMonitor } from "@/components/performance/PerformanceMonitor";

function makeQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        // 60s par défaut : la plupart des endpoints stats/sessions ne
        // bougent pas pendant la consultation. Polling ciblé via
        // refetchInterval sur les hooks qui en ont besoin.
        staleTime: 60 * 1000,
        // Pas de refetch automatique au focus (le user scope est rare,
        // ça génère du bruit pour des données qui ne changent pas vite).
        refetchOnWindowFocus: false,
        retry: (failureCount, error) => {
          // 4xx = client error, on ne réessaie pas
          if (error instanceof Error && /^4\d\d/.test(error.message)) {
            return false;
          }
          return failureCount < 2;
        },
      },
    },
  });
}

let browserQueryClient: QueryClient | undefined;

function getQueryClient(): QueryClient {
  if (typeof window === "undefined") {
    // Server : nouvelle instance à chaque request (sinon partagé entre
    // requêtes → fuite de cache cross-utilisateurs).
    return makeQueryClient();
  }
  // Browser : singleton.
  browserQueryClient ??= makeQueryClient();
  return browserQueryClient;
}

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(() => getQueryClient());
  return (
    <QueryClientProvider client={queryClient}>
      <NuqsAdapter>
        <PerformanceMonitor />
        {children}
      </NuqsAdapter>
    </QueryClientProvider>
  );
}
