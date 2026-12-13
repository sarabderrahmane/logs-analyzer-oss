import { describe, it, expect } from "vitest";
import { render } from "@testing-library/react";

import { Skeleton } from "./Skeleton";

describe("<Skeleton>", () => {
  it("renders an aria-hidden div", () => {
    const { container } = render(<Skeleton className="h-8 w-32" />);
    const div = container.firstElementChild as HTMLElement | null;
    expect(div).not.toBeNull();
    expect(div!.getAttribute("aria-hidden")).toBe("true");
    expect(div!.className).toMatch(/h-8/);
  });

  it("includes shimmer animation class by default", () => {
    const { container } = render(<Skeleton />);
    expect((container.firstElementChild as HTMLElement).className).toMatch(
      /animate-pulse/,
    );
  });

  it("omits shimmer animation when shimmer={false}", () => {
    const { container } = render(<Skeleton shimmer={false} />);
    expect(
      (container.firstElementChild as HTMLElement).className,
    ).not.toMatch(/animate-pulse/);
  });
});
