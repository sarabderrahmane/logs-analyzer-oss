/**
 * T-F-49 — Tests CompareClient.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

// CompareClient utilise useRouter/usePathname/useSearchParams qui exigent
// un app-router monté. En jsdom on n'a pas le contexte ; on mocke
// next/navigation pour rester sur le rendu pur du composant.
vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: vi.fn(),
    push: vi.fn(),
    refresh: vi.fn(),
    back: vi.fn(),
    forward: vi.fn(),
    prefetch: vi.fn(),
  }),
  usePathname: () => "/sessions/compare",
  useSearchParams: () => new URLSearchParams(),
}));

import { CompareClient } from "./CompareClient";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("CompareClient", () => {
  it("renders 2-tabs and pickers initially", () => {
    render(<CompareClient />, { wrapper: wrapper() });
    expect(screen.getByRole("tab", { name: "2 sessions" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "2 périodes" })).toBeInTheDocument();
    expect(
      screen.getByText(/Sélectionnez deux sessions distinctes/),
    ).toBeInTheDocument();
  });
});
