import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  ExportButton,
  buildBackendExportUrl,
} from "./ExportButton";

describe("buildBackendExportUrl (T-F-31)", () => {
  it("builds URL with format and params", () => {
    const url = buildBackendExportUrl(
      "abc",
      "/top-urls",
      { url_glob: "%foo%", per_page: 100 },
      "xlsx",
    );
    expect(url).toContain("/api/v1/sessions/abc/top-urls");
    expect(url).toContain("format=xlsx");
    expect(url).toContain("url_glob=%25foo%25");
    expect(url).toContain("per_page=100");
  });

  it("encodes array params as repeated entries", () => {
    const url = buildBackendExportUrl(
      "s1",
      "/top-urls",
      { tag: ["a", "b"] },
      "csv",
    );
    expect(url).toContain("tag=a&tag=b");
  });

  it("skips null/undefined values", () => {
    const url = buildBackendExportUrl(
      "s1",
      "/top-urls",
      { x: null, y: undefined, z: 1 },
      "csv",
    );
    expect(url).not.toContain("x=");
    expect(url).not.toContain("y=");
    expect(url).toContain("z=1");
  });
});

describe("ExportButton (T-F-31)", () => {
  let assignSpy: ReturnType<typeof vi.fn>;
  beforeEach(() => {
    assignSpy = vi.fn();
    Object.defineProperty(window, "location", {
      configurable: true,
      value: { ...window.location, assign: assignSpy },
    });
  });
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders the dropdown menu with 4 formats", async () => {
    render(<ExportButton sessionId="s1" params={{}} />);
    expect(
      screen.getByRole("menu", { name: /Formats d'export/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Exporter en CSV/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Exporter en Excel/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Exporter en JSON/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Exporter en Parquet/i }),
    ).toBeInTheDocument();
  });

  it("delegates Excel/Parquet to the backend via window.location.assign", async () => {
    const user = userEvent.setup();
    render(<ExportButton sessionId="s1" params={{ url_glob: "x" }} />);
    await user.click(
      screen.getByRole("button", { name: /Exporter en Excel/i }),
    );
    expect(assignSpy).toHaveBeenCalledTimes(1);
    const url = assignSpy.mock.calls[0][0] as string;
    expect(url).toContain("format=xlsx");
    expect(url).toContain("url_glob=x");
  });

  it("delegates CSV to backend when no rows are provided", async () => {
    const user = userEvent.setup();
    render(<ExportButton sessionId="s1" params={{}} />);
    await user.click(
      screen.getByRole("button", { name: /Exporter en CSV/i }),
    );
    expect(assignSpy).toHaveBeenCalledTimes(1);
    expect(assignSpy.mock.calls[0][0]).toContain("format=csv");
  });

  it("uses client-side CSV when rows are provided and < threshold", async () => {
    const user = userEvent.setup();
    // Stub the URL/anchor mechanism for jsdom
    const createObjectURL = vi.fn().mockReturnValue("blob:fake");
    const revokeObjectURL = vi.fn();
    Object.defineProperty(URL, "createObjectURL", {
      configurable: true,
      value: createObjectURL,
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      configurable: true,
      value: revokeObjectURL,
    });

    render(
      <ExportButton
        sessionId="s1"
        params={{}}
        rows={[
          { url: "/a", hits: 10 },
          { url: "/b", hits: 5 },
        ]}
      />,
    );
    await user.click(
      screen.getByRole("button", { name: /Exporter en CSV/i }),
    );
    // Client CSV path → Blob created, no backend assign
    expect(createObjectURL).toHaveBeenCalledTimes(1);
    expect(assignSpy).not.toHaveBeenCalled();
  });
});
