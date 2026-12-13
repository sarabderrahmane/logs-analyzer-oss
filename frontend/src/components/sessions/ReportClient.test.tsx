/**
 * Phase 6.6 — Tests ReportClient (liens rapport + envoi e-mail).
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ReportClient } from "./ReportClient";

function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("ReportClient", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => vi.restoreAllMocks());
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("lie vers le rapport HTML du backend (ouvrir + télécharger)", () => {
    render(<ReportClient sessionId="abc-123" />, { wrapper: wrapper() });
    const open = screen.getByRole("link", {
      name: "Ouvrir le rapport imprimable",
    });
    expect(open).toHaveAttribute("href", "/api/v1/sessions/abc-123/report.html");
    expect(open).toHaveAttribute("target", "_blank");

    const dl = screen.getByRole("link", { name: "Télécharger le HTML" });
    expect(dl).toHaveAttribute(
      "href",
      "/api/v1/sessions/abc-123/report.html?download=1",
    );
  });

  it("envoie le rapport par e-mail", async () => {
    const calls: { url: string; body: unknown }[] = [];
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      calls.push({ url: String(input), body: JSON.parse(String(init?.body)) });
      return new Response(JSON.stringify({ sent: true, to: "seo@x.com" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }) as typeof fetch;

    render(<ReportClient sessionId="s1" />, { wrapper: wrapper() });
    fireEvent.change(screen.getByLabelText("Destinataire du rapport"), {
      target: { value: "seo@x.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Envoyer" }));

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/envoyé à seo@x.com/);
    });
    expect(calls[0]?.url).toContain("/report/email");
    expect(calls[0]?.body).toEqual({ to: "seo@x.com" });
  });

  it("crée un lien de partage et affiche l'URL résolvable", async () => {
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST" && String(input).endsWith("/report/share")) {
        return new Response(
          JSON.stringify({
            id: "tok123",
            url: "/api/v1/sessions/s1/report/shared/tok123",
            expires_at: "2026-08-15T00:00:00Z",
          }),
          { status: 201, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response("{}", { status: 200 });
    }) as typeof fetch;

    render(<ReportClient sessionId="s1" />, { wrapper: wrapper() });
    fireEvent.click(screen.getByRole("button", { name: "Créer un lien" }));

    await waitFor(() => {
      const input = screen.getByLabelText("Lien de partage") as HTMLInputElement;
      expect(input.value).toContain("/api/v1/sessions/s1/report/shared/tok123");
    });
    expect(screen.getByText(/expire le 2026-08-15/)).toBeInTheDocument();
  });

  it("message clair quand la diffusion e-mail n'est pas configurée (503)", async () => {
    globalThis.fetch = vi.fn(async () =>
      new Response("no smtp", { status: 503 }),
    ) as typeof fetch;

    render(<ReportClient sessionId="s1" />, { wrapper: wrapper() });
    fireEvent.change(screen.getByLabelText("Destinataire du rapport"), {
      target: { value: "seo@x.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Envoyer" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        /non configurée/,
      );
    });
  });
});
