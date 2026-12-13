/**
 * Phase 4.3 étape 1 — panneau de gestion des membres d'un projet.
 */
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectMembersPanel } from "./ProjectMembersPanel";

const MEMBER = {
  id: "m1",
  user_email: "seo@example.com",
  project_id: "p1",
  role: "viewer",
  created_at: "2026-07-12T10:00:00Z",
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("ProjectMembersPanel", () => {
  const originalFetch = globalThis.fetch;
  beforeEach(() => vi.restoreAllMocks());
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("lists members and removes one", async () => {
    const calls: Array<{ url: string; method: string }> = [];
    let removed = false;
    globalThis.fetch = vi.fn().mockImplementation(
      (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = init?.method ?? "GET";
        calls.push({ url, method });
        if (method === "DELETE") {
          removed = true;
          return Promise.resolve(json({ status: "deleted" }));
        }
        return Promise.resolve(json(removed ? [] : [MEMBER]));
      },
    );

    render(<ProjectMembersPanel projectSlug="tenant-a" />);
    await waitFor(() => {
      expect(screen.getByText("seo@example.com")).toBeInTheDocument();
    });

    const user = userEvent.setup();
    await user.click(
      screen.getByRole("button", { name: /Retirer seo@example.com/i }),
    );
    await waitFor(() => {
      expect(screen.queryByText("seo@example.com")).not.toBeInTheDocument();
    });
    expect(
      calls.some(
        (c) =>
          c.method === "DELETE" &&
          c.url.includes("/projects/tenant-a/members/seo%40example.com"),
      ),
    ).toBe(true);
  });

  it("adds a member through the form", async () => {
    let added = false;
    globalThis.fetch = vi.fn().mockImplementation(
      (input: RequestInfo | URL, init?: RequestInit) => {
        const method = init?.method ?? "GET";
        if (method === "POST") {
          added = true;
          return Promise.resolve(json(MEMBER, 201));
        }
        return Promise.resolve(json(added ? [MEMBER] : []));
      },
    );

    render(<ProjectMembersPanel projectSlug="tenant-a" />);
    await waitFor(() => {
      expect(screen.getByText(/Aucun membre/)).toBeInTheDocument();
    });

    const user = userEvent.setup();
    await user.type(
      screen.getByLabelText(/Email du membre/i),
      "seo@example.com",
    );
    await user.click(screen.getByRole("button", { name: "Ajouter" }));
    await waitFor(() => {
      expect(screen.getByText("seo@example.com")).toBeInTheDocument();
    });
  });

  it("shows the admin-only message on 403", async () => {
    globalThis.fetch = vi
      .fn()
      .mockResolvedValue(new Response("forbidden", { status: 403 }));
    render(<ProjectMembersPanel projectSlug="tenant-a" />);
    await waitFor(() => {
      expect(
        screen.getByText(/réservée aux administrateurs/i),
      ).toBeInTheDocument();
    });
  });
});
