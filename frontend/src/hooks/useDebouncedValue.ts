"use client";

/**
 * Helper minimal : retourne `value` après `delayMs` ms d'inactivité.
 * Utilisé par T-F-29 (AggregationsPanel) pour éviter de spammer le
 * backend à chaque keystroke du QueryBuilder.
 */

import { useEffect, useState } from "react";

export function useDebouncedValue<T>(value: T, delayMs = 300): T {
  const [debounced, setDebounced] = useState<T>(value);
  useEffect(() => {
    const handle = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(handle);
  }, [value, delayMs]);
  return debounced;
}
