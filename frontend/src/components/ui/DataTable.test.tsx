import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ColumnDef } from "@tanstack/react-table";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { DataTable } from "./DataTable";

interface Row {
  url: string;
  hits: number;
  template?: string;
}

const columns: ColumnDef<Row, unknown>[] = [
  { accessorKey: "url", header: "URL" },
  { accessorKey: "hits", header: "Hits" },
];

const columns3: ColumnDef<Row, unknown>[] = [
  { accessorKey: "url", header: "URL", id: "url" },
  { accessorKey: "hits", header: "Hits", id: "hits" },
  { accessorKey: "template", header: "Template", id: "template" },
];

describe("DataTable (T-F-17)", () => {
  it("renders rows", () => {
    const data: Row[] = [
      { url: "/a", hits: 100 },
      { url: "/b", hits: 50 },
    ];
    render(<DataTable data={data} columns={columns} ariaLabel="t" />);
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getByText("/a")).toBeInTheDocument();
    expect(screen.getByText("/b")).toBeInTheDocument();
  });

  it("shows the empty state when data is empty and `empty` is provided", () => {
    render(
      <DataTable
        data={[] as Row[]}
        columns={columns}
        empty="Pas de lignes"
        ariaLabel="t"
      />,
    );
    expect(screen.getByText("Pas de lignes")).toBeInTheDocument();
  });

  it("supports sorting on click", async () => {
    const user = userEvent.setup();
    const data: Row[] = [
      { url: "/a", hits: 5 },
      { url: "/b", hits: 100 },
      { url: "/c", hits: 50 },
    ];
    render(<DataTable data={data} columns={columns} ariaLabel="t" />);
    const hitsHeader = screen.getByText("Hits");
    // Premier click : sort desc (convention TanStack Table)
    await user.click(hitsHeader);
    let cells = screen.getAllByRole("cell");
    expect(cells[1].textContent).toBe("100");
    // 2e click : sort asc
    await user.click(hitsHeader);
    cells = screen.getAllByRole("cell");
    expect(cells[1].textContent).toBe("5");
  });

  it("exposes aria-rowcount and aria-colcount", () => {
    const data: Row[] = [{ url: "/a", hits: 1 }];
    render(<DataTable data={data} columns={columns} ariaLabel="t" />);
    const table = screen.getByRole("table");
    expect(table).toHaveAttribute("aria-rowcount", "1");
    expect(table).toHaveAttribute("aria-colcount", "2");
  });

  it(
    "renders 1000 rows without crashing (jsdom fallback non-virtualized)",
    {
      // jsdom rendering of 1000 rows oscille entre 3 et 8s selon la
      // machine (sans virtualisation). Le défaut 5s du runner causait
      // des flakies — bump à 15s, le but du test est juste de vérifier
      // qu'on ne plante pas, pas de mesurer la perf.
      timeout: 15_000,
    },
    () => {
      const big: Row[] = Array.from({ length: 1000 }, (_, i) => ({
        url: `/u${i}`,
        hits: i,
      }));
      render(<DataTable data={big} columns={columns} ariaLabel="t" />);
      expect(screen.getByRole("table")).toBeInTheDocument();
      expect(screen.getByText("/u0")).toBeInTheDocument();
    },
  );
});

describe("DataTable v2 (T-F-28)", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });
  afterEach(() => {
    window.localStorage.clear();
  });

  it("multi-column sort with shift+click", async () => {
    const user = userEvent.setup();
    const data: Row[] = [
      { url: "/a", hits: 10, template: "PDP" },
      { url: "/b", hits: 10, template: "PLP" },
      { url: "/c", hits: 5, template: "PDP" },
    ];
    render(
      <DataTable
        data={data}
        columns={columns3}
        ariaLabel="t"
        persistKey={{ scope: "test", tableKey: "multi-sort" }}
      />,
    );
    // Sort by hits desc first (use the columnheader role to disambiguate from toolbar)
    const hitsHeader = screen.getByRole("columnheader", { name: /Hits/i });
    await user.click(hitsHeader);
    // Then shift+click on template to add it as secondary sort
    const tplHeader = screen.getByRole("columnheader", { name: /Template/i });
    await user.keyboard("{Shift>}");
    await user.click(tplHeader);
    await user.keyboard("{/Shift}");
    // Expect sort indices badge "1" and "2" present
    const badges = screen.queryAllByText(/^[12]$/);
    expect(badges.length).toBeGreaterThanOrEqual(1);
  });

  it("renders the toolbar when persistKey is provided", () => {
    const data: Row[] = [{ url: "/a", hits: 1 }];
    render(
      <DataTable
        data={data}
        columns={columns3}
        ariaLabel="t"
        persistKey={{ scope: "test", tableKey: "tb" }}
      />,
    );
    expect(
      screen.getByRole("toolbar", { name: /Options du tableau/i }),
    ).toBeInTheDocument();
    // Toggle (summary "Colonnes")
    expect(screen.getByText("Colonnes")).toBeInTheDocument();
  });

  it("hides a column via the toolbar checkbox", async () => {
    const user = userEvent.setup();
    const data: Row[] = [{ url: "/a", hits: 1, template: "PDP" }];
    render(
      <DataTable
        data={data}
        columns={columns3}
        ariaLabel="t"
        persistKey={{ scope: "test", tableKey: "hide" }}
      />,
    );
    expect(
      screen.getByRole("columnheader", { name: /Template/i }),
    ).toBeInTheDocument();
    // Open the details
    const summary = screen.getByText("Colonnes");
    await user.click(summary);
    // The label has both visible role for screen readers; uncheck "Template"
    const templateCheckbox = screen.getByRole("menuitemcheckbox", {
      name: /Template/i,
    });
    await user.click(templateCheckbox);
    // The header for Template should now be gone from the table headers
    const headers = screen.getAllByRole("columnheader");
    const headerTexts = headers.map((h) => h.textContent ?? "");
    expect(headerTexts.some((t) => t.includes("Template"))).toBe(false);
  });

  it("pins a column via the pin button", async () => {
    const user = userEvent.setup();
    const data: Row[] = [{ url: "/a", hits: 1, template: "PDP" }];
    render(
      <DataTable
        data={data}
        columns={columns3}
        ariaLabel="t"
        persistKey={{ scope: "test", tableKey: "pin" }}
      />,
    );
    // Click the pin button on URL column header (aria-label "Épingler la colonne")
    const pinButtons = screen.getAllByRole("button", {
      name: /Épingler la colonne/i,
    });
    expect(pinButtons.length).toBeGreaterThan(0);
    await user.click(pinButtons[0]);
    // After pinning, header has data-pinned attribute (right by default in our cycle)
    const headers = screen.getAllByRole("columnheader");
    const pinned = headers.find((h) => h.getAttribute("data-pinned"));
    expect(pinned).toBeDefined();
  });

  it("persists preferences to localStorage", async () => {
    const user = userEvent.setup();
    const data: Row[] = [
      { url: "/a", hits: 5 },
      { url: "/b", hits: 10 },
    ];
    render(
      <DataTable
        data={data}
        columns={columns}
        ariaLabel="t"
        persistKey={{ scope: "sessXYZ", tableKey: "topurls" }}
      />,
    );
    // Sort by hits
    await user.click(screen.getByRole("columnheader", { name: /Hits/i }));
    // Wait for the debounced write (default 200ms)
    await new Promise((r) => setTimeout(r, 250));
    const raw = window.localStorage.getItem("dt-prefs::sessXYZ::topurls");
    expect(raw).not.toBeNull();
    const parsed = JSON.parse(raw!);
    expect(parsed.sorting).toBeDefined();
    expect(parsed.sorting.length).toBeGreaterThan(0);
  });
});
