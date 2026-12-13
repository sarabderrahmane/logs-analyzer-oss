import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { NuqsTestingAdapter } from "nuqs/adapters/testing";

import { FilterBar } from "./FilterBar";

describe("FilterBar (T-F-24)", () => {
  it("renders period / bot / status / url-pattern facets", () => {
    render(
      <NuqsTestingAdapter>
        <FilterBar />
      </NuqsTestingAdapter>,
    );
    expect(screen.getByLabelText(/Période/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Bot family/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Filtre status code/i)).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/\^\/products/)).toBeInTheDocument();
  });

  it("respects the `facets` prop subset", () => {
    render(
      <NuqsTestingAdapter>
        <FilterBar facets={["period"]} />
      </NuqsTestingAdapter>,
    );
    expect(screen.getByLabelText(/Période/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Bot family/i)).not.toBeInTheDocument();
  });

  it("hydrates from URL search params", () => {
    render(
      <NuqsTestingAdapter searchParams="?period=7d&bot=googlebot">
        <FilterBar />
      </NuqsTestingAdapter>,
    );
    const period = screen.getByLabelText(/Période/i) as HTMLSelectElement;
    const bot = screen.getByLabelText(/Bot family/i) as HTMLSelectElement;
    expect(period.value).toBe("7d");
    expect(bot.value).toBe("googlebot");
  });
});
