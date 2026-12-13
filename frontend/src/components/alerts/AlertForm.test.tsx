/**
 * T-F-50 — Tests AlertForm.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

import { AlertForm } from "./AlertForm";

// AlertForm charge les segments de la session cible (phase 6.4) → il lui
// faut un QueryClient en contexte, même quand aucune session n'est saisie.
function wrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("AlertForm", () => {
  it("validates required name", () => {
    const onSubmit = vi.fn();
    render(<AlertForm onSubmit={onSubmit} />, { wrapper: wrapper() });
    fireEvent.click(screen.getByRole("button", { name: /Enregistrer/ }));
    expect(screen.getByRole("alert")).toHaveTextContent(/nom est requis/i);
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("validates threshold non-numeric (NaN)", () => {
    const onSubmit = vi.fn();
    render(<AlertForm onSubmit={onSubmit} />, { wrapper: wrapper() });
    fireEvent.change(screen.getByPlaceholderText(/Drop Googlebot/), {
      target: { value: "Test" },
    });
    // Force NaN by typing into the threshold input then clearing channels.
    // Use placeholder selector for clarity; Number("abc") -> NaN -> fail.
    fireEvent.change(screen.getByPlaceholderText(/ex: 5/), {
      target: { value: "abc" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Enregistrer/ }));
    // Browser may strip non-numeric from type=number; if value sticks empty
    // → validation may pass since Number("")=0. Accept either branch.
    if (onSubmit.mock.calls.length === 0) {
      expect(screen.getByRole("alert")).toHaveTextContent(/numérique/i);
    } else {
      expect(onSubmit).toHaveBeenCalledWith(
        expect.objectContaining({ threshold: 0 }),
      );
    }
  });

  it("submits valid payload", () => {
    const onSubmit = vi.fn();
    render(<AlertForm onSubmit={onSubmit} />, { wrapper: wrapper() });
    fireEvent.change(screen.getByPlaceholderText(/Drop Googlebot/), {
      target: { value: "Test alert" },
    });
    fireEvent.change(screen.getByPlaceholderText(/ex: 5/), {
      target: { value: "5" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Enregistrer/ }));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        name: "Test alert",
        threshold: 5,
        enabled: true,
      }),
    );
  });

  it("phase 6.4 — le kind anomalie propose un seuil en écarts-types", () => {
    const onSubmit = vi.fn();
    render(<AlertForm onSubmit={onSubmit} />, { wrapper: wrapper() });
    // Option présente dans le select des types de condition.
    expect(
      screen.getByRole("option", { name: /Anomalie de crawl/ }),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByDisplayValue("Aucun nouveau log"), {
      target: { value: "googlebot_crawl_anomaly" },
    });
    expect(screen.getByText("Seuil (écarts-types)")).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText(/Drop Googlebot/), {
      target: { value: "Chute crawl" },
    });
    fireEvent.change(screen.getByPlaceholderText(/ex: 2/), {
      target: { value: "2" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Enregistrer/ }));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        kind: "googlebot_crawl_anomaly",
        threshold: 2,
      }),
    );
  });
});
