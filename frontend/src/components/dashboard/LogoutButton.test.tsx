/**
 * BFF auth (audit P0.1) — Tests pour LogoutButton.
 *
 * L'état de session vient du cookie non-HttpOnly ``la_role`` ; le clic
 * poste au route handler Next ``/api/auth/logout`` (qui révoque le
 * refresh côté backend et efface les cookies HttpOnly).
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";

import { LogoutButton } from "./LogoutButton";

function clearRoleCookie() {
  document.cookie = "la_role=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT";
}

describe("LogoutButton", () => {
  let assignSpy: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    clearRoleCookie();
    assignSpy = vi.fn();
    Object.defineProperty(window, "location", {
      configurable: true,
      value: { ...window.location, pathname: "/sessions", assign: assignSpy },
    });
  });
  afterEach(() => {
    clearRoleCookie();
    vi.restoreAllMocks();
  });

  it("renders nothing when no session (dev mode or anonymous)", () => {
    const { container } = render(<LogoutButton />);
    expect(container.firstChild).toBeNull();
  });

  it("renders the button when a session cookie is present", () => {
    document.cookie = "la_role=admin; path=/";
    render(<LogoutButton />);
    expect(
      screen.getByRole("button", { name: /se déconnecter/i }),
    ).toBeInTheDocument();
  });

  it("posts to the BFF logout route and redirects on click", async () => {
    document.cookie = "la_role=admin; path=/";
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200 }));
    render(<LogoutButton />);
    fireEvent.click(screen.getByRole("button", { name: /se déconnecter/i }));
    expect(fetchSpy).toHaveBeenCalledWith(
      "/api/auth/logout",
      expect.objectContaining({ method: "POST", keepalive: true }),
    );
    // La navigation attend la purge des cookies (réponse du BFF) — async.
    await waitFor(() => expect(assignSpy).toHaveBeenCalledWith("/login"));
  });

  it("redirects even if the logout request fails", async () => {
    document.cookie = "la_role=admin; path=/";
    vi.spyOn(globalThis, "fetch").mockImplementation(() => {
      throw new Error("network down");
    });
    render(<LogoutButton />);
    fireEvent.click(screen.getByRole("button", { name: /se déconnecter/i }));
    await waitFor(() => expect(assignSpy).toHaveBeenCalledWith("/login"));
  });
});
