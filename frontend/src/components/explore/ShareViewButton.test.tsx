import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ShareViewButton } from "./ShareViewButton";
import { emptyQueryState } from "@/lib/queryBuilder/types";

describe("ShareViewButton (T-F-33 / phase 5.7)", () => {
  // Persistent clipboard mock that survives vi.clearAllMocks (we don't use it).
  const writeText = vi.fn().mockResolvedValue(undefined);
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    writeText.mockReset();
    writeText.mockResolvedValue(undefined);
    Object.defineProperty(globalThis.navigator, "clipboard", {
      configurable: true,
      writable: true,
      value: { writeText },
    });
    globalThis.fetch = originalFetch;
  });

  function mockShortLink(id: string | null) {
    globalThis.fetch = vi.fn().mockImplementation(() => {
      if (id === null) {
        return Promise.resolve(new Response("boom", { status: 503 }));
      }
      return Promise.resolve(
        new Response(JSON.stringify({ id }), {
          status: 201,
          headers: { "Content-Type": "application/json" },
        }),
      );
    });
  }

  it("renders the button", () => {
    render(<ShareViewButton sessionId="s1" state={emptyQueryState()} />);
    expect(
      screen.getByRole("button", { name: /Partager cette vue/i }),
    ).toBeInTheDocument();
  });

  it("copies a short #s= link when the server responds", async () => {
    mockShortLink("Ab3dEf9hIjk");
    const user = userEvent.setup();
    Object.defineProperty(globalThis.navigator, "clipboard", {
      configurable: true,
      writable: true,
      value: { writeText },
    });
    render(<ShareViewButton sessionId="s1" state={emptyQueryState()} />);
    await user.click(
      screen.getByRole("button", { name: /Partager cette vue/i }),
    );
    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/Lien court copié/i);
    });
    const url = writeText.mock.calls[0][0] as string;
    expect(url).toMatch(/#s=Ab3dEf9hIjk$/);
    expect(url.length).toBeLessThan(200);
  });

  it("falls back to the legacy #q= hash when the server fails", async () => {
    mockShortLink(null);
    const user = userEvent.setup();
    Object.defineProperty(globalThis.navigator, "clipboard", {
      configurable: true,
      writable: true,
      value: { writeText },
    });
    render(<ShareViewButton sessionId="s1" state={emptyQueryState()} />);
    await user.click(
      screen.getByRole("button", { name: /Partager cette vue/i }),
    );
    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/Lien copié/i);
    });
    const url = writeText.mock.calls[0][0] as string;
    expect(url).toMatch(/#q=.+/);
  });

  it("shows error feedback when clipboard fails", async () => {
    mockShortLink("Ab3dEf9hIjk");
    const user = userEvent.setup();
    // Re-install AFTER setup so the rejecting mock wins.
    Object.defineProperty(globalThis.navigator, "clipboard", {
      configurable: true,
      writable: true,
      value: {
        writeText: vi.fn().mockRejectedValue(new Error("denied")),
      },
    });
    render(<ShareViewButton sessionId="s1" state={emptyQueryState()} />);
    await user.click(
      screen.getByRole("button", { name: /Partager cette vue/i }),
    );
    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/denied/i);
    });
  });
});
