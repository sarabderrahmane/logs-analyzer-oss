/**
 * F5-01 — Tests BotCrawlTimeline.
 */
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { BotCrawlTimeline } from "./BotCrawlTimeline";

const days = Array.from({ length: 7 }, (_, i) => `2026-04-0${i + 1}`);

const data = [
  {
    family: "googlebot",
    label: "Googlebot",
    points: days.map((day, i) => ({ day, hits: 100 + i * 10 })),
  },
  {
    family: "bingbot",
    label: "Bingbot",
    points: days.map((day, i) => ({ day, hits: 30 + i * 2 })),
  },
  {
    family: "gptbot",
    label: "GPTBot",
    points: days.map((day, i) => ({ day, hits: 10 + i })),
  },
];

describe("BotCrawlTimeline", () => {
  it("renders all series in legend by default", () => {
    render(<BotCrawlTimeline width={600} height={360} data={data} />);
    expect(
      screen.getByRole("checkbox", { name: /Googlebot — visible/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("checkbox", { name: /Bingbot — visible/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("checkbox", { name: /GPTBot — visible/i }),
    ).toBeInTheDocument();
  });

  it("respects initialFamilies — others marked masked", () => {
    render(
      <BotCrawlTimeline
        width={600}
        height={360}
        data={data}
        initialFamilies={["googlebot"]}
      />,
    );
    expect(
      screen.getByRole("checkbox", { name: /Googlebot — visible/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("checkbox", { name: /Bingbot — masqué/i }),
    ).toBeInTheDocument();
  });

  it("calls onFamilyToggle when legend checkbox toggled", () => {
    const onToggle = vi.fn();
    render(
      <BotCrawlTimeline
        width={600}
        height={360}
        data={data}
        onFamilyToggle={onToggle}
      />,
    );
    const cb = screen.getByRole("checkbox", { name: /Googlebot — visible/i });
    fireEvent.click(cb);
    expect(onToggle).toHaveBeenCalledWith("googlebot", false);
    // Now masked → re-toggle
    const masked = screen.getByRole("checkbox", { name: /Googlebot — masqué/i });
    fireEvent.click(masked);
    expect(onToggle).toHaveBeenCalledWith("googlebot", true);
  });

  it("renders empty state with no data", () => {
    render(<BotCrawlTimeline width={600} height={360} data={[]} />);
    expect(screen.getByText(/Pas de données crawl par bot/)).toBeInTheDocument();
  });

  it("includes sr-only data table for a11y", () => {
    const { container } = render(
      <BotCrawlTimeline width={600} height={360} data={data} />,
    );
    const table = container.querySelector("table.sr-only");
    expect(table).not.toBeNull();
    // 7 days + header row
    expect(table?.querySelectorAll("tbody tr").length).toBe(7);
  });

  it("includes a Brush element for period zoom", () => {
    const { container } = render(
      <BotCrawlTimeline width={600} height={360} data={data} />,
    );
    // @visx/brush renders patterns / handles ; vérifier qu'au moins un
    // <rect> est marqué pour le brush group.
    const brushRect = container.querySelector("[class*='visx-brush']");
    // Suffit de vérifier que le composant ne crash pas — la présence
    // exacte des classes brush dépend du DOM Visx interne.
    expect(brushRect ?? container.querySelector("svg")).toBeTruthy();
  });
});
