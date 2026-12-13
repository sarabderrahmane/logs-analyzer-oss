import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { PresetMenu } from "./PresetMenu";
import { PRESETS } from "@/lib/presets";

describe("PresetMenu (T-F-34)", () => {
  it("lists all 12 presets in the menu", () => {
    render(<PresetMenu onApply={() => {}} />);
    const menu = screen.getByRole("menu", { name: /Presets d'analyse SEO/i });
    expect(menu).toBeInTheDocument();
    const items = screen.getAllByRole("menuitem");
    expect(items).toHaveLength(12);
  });

  it("calls onApply with the preset's QueryState when clicked", async () => {
    const user = userEvent.setup();
    const onApply = vi.fn();
    render(<PresetMenu onApply={onApply} />);
    const first = screen.getAllByRole("menuitem")[0];
    await user.click(first);
    expect(onApply).toHaveBeenCalledTimes(1);
    const arg = onApply.mock.calls[0][0];
    expect(arg.groups).toBeDefined();
    expect(arg.groups.length).toBeGreaterThanOrEqual(1);
  });

  it("renders preset names visible in the DOM", () => {
    render(<PresetMenu onApply={() => {}} />);
    for (const p of PRESETS) {
      expect(screen.getByText(p.name)).toBeInTheDocument();
    }
  });
});
