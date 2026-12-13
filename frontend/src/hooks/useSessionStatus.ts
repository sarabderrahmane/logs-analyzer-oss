"use client";

/**
 * T-F-12 — Hook TanStack Query qui poll le statut d'une session.
 *
 * Usage typique : `<PendingShell>`. Le hook polle GET /api/sessions/{id}
 * tant que `status === processing | created`. Dès que `status === processed`
 * ou `failed`, le polling s'arrête (refetchInterval=false).
 *
 * Avantages vs le useEffect manuel précédent :
 *  - cleanup garanti (queryClient gère l'unmount)
 *  - retry/backoff configurable au niveau global (cf. providers.tsx)
 *  - cache partagé : si plusieurs composants demandent la même session
 *    en même temps, 1 seule requête.
 */

import { useQuery } from "@tanstack/react-query";

import { type Session, getSession } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";

interface UseSessionStatusOpts {
  enabled?: boolean;
  /** Intervalle de poll. Default 2.5s tant que terminal != true. */
  pollIntervalMs?: number;
  initialData?: Session;
}

const TERMINAL_STATUSES = new Set(["processed", "failed"]);

export function useSessionStatus(
  id: string,
  opts: UseSessionStatusOpts = {},
) {
  const interval = opts.pollIntervalMs ?? 2500;
  return useQuery<Session>({
    queryKey: queryKeys.sessions.detail(id),
    queryFn: () => getSession(id),
    enabled: opts.enabled ?? Boolean(id),
    initialData: opts.initialData,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (!status) return interval;
      return TERMINAL_STATUSES.has(status) ? false : interval;
    },
    // Pas de stale time : on veut toujours la dernière valeur quand on
    // poll (sinon TanStack peut renvoyer le cache et masquer le poll).
    staleTime: 0,
  });
}
