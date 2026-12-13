/**
 * Phase 5.5 — sidebar responsive : drawer mobile ouvert par le hamburger,
 * fermé par Escape / backdrop. jsdom n'applique pas les media queries :
 * on vérifie le contrat classes + ARIA, pas le rendu visuel.
 */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { GlobalSidebar } from "./GlobalSidebar";

vi.mock("next/navigation", () => ({
  usePathname: () => "/sessions",
}));

vi.mock("./LogoutButton", () => ({
  LogoutButton: () => <div data-testid="logout" />,
}));

describe("GlobalSidebar (phase 5.5 responsive)", () => {
  it("renders nav landmarks and the mobile toggle closed by default", () => {
    render(<GlobalSidebar />);
    const toggle = screen.getByRole("button", { name: /Ouvrir la navigation/i });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    const aside = screen.getByRole("navigation", {
      name: "Navigation principale",
    });
    // Fermée : retirée du flux mobile (le desktop la réaffiche via lg:flex).
    expect(aside.className).toContain("hidden");
    expect(aside.className).toContain("lg:flex");
  });

  it("opens as an overlay drawer and closes with Escape", async () => {
    const user = userEvent.setup();
    render(<GlobalSidebar />);
    await user.click(screen.getByRole("button", { name: /Ouvrir la navigation/i }));

    const toggle = screen.getByRole("button", { name: /Fermer la navigation/i });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    const aside = screen.getByRole("navigation", {
      name: "Navigation principale",
    });
    expect(aside.className).toContain("fixed");
    expect(aside.className).not.toContain("hidden");

    await user.keyboard("{Escape}");
    expect(
      screen.getByRole("button", { name: /Ouvrir la navigation/i }),
    ).toHaveAttribute("aria-expanded", "false");
  });

  it("shows the Crawl Observatory tagline (Botify-like retiré)", () => {
    render(<GlobalSidebar />);
    expect(screen.getByText("Crawl Observatory")).toBeInTheDocument();
    expect(screen.queryByText(/Botify-like/)).not.toBeInTheDocument();
  });

  it("phase 5.6 — libellés de navigation en français cohérent", () => {
    render(<GlobalSidebar />);
    for (const label of [
      "Espace de travail",
      "Comparer",
      "Alertes",
      "Administration",
      "Projets",
      "Intégrations",
      "Réglages",
    ]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
    // Plus aucun libellé anglais résiduel dans la chrome.
    for (const eng of ["Alerts", "Projects", "Settings", "Compare", "Workspace"]) {
      expect(screen.queryByText(eng)).not.toBeInTheDocument();
    }
  });
});
