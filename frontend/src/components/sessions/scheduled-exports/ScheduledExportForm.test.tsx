import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ScheduledExportForm } from "./ScheduledExportForm";

describe("ScheduledExportForm", () => {
  it("submits a valid create payload with default cron preset", () => {
    const onSubmit = vi.fn();
    render(<ScheduledExportForm mode="create" onSubmit={onSubmit} />);
    fireEvent.click(screen.getByRole("button", { name: /Créer/ }));
    expect(onSubmit).toHaveBeenCalledTimes(1);
    const payload = onSubmit.mock.calls[0]![0];
    expect(payload).toMatchObject({
      resource: "top-urls",
      fmt: "csv",
      enabled: true,
    });
    expect(payload.cron).toMatch(/^\S+\s+\S+\s+\S+\s+\S+\s+\S+$/);
    expect(payload.params).toMatchObject({ bot_family: "googlebot" });
  });

  it("rejects status_min out of [100, 599]", () => {
    const onSubmit = vi.fn();
    render(<ScheduledExportForm mode="create" onSubmit={onSubmit} />);
    fireEvent.change(screen.getByPlaceholderText("100"), {
      target: { value: "50" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Créer/ }));
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent(/status_min/i);
  });

  it("rejects limit out of [1, 1_000_000]", () => {
    const onSubmit = vi.fn();
    render(<ScheduledExportForm mode="create" onSubmit={onSubmit} />);
    fireEvent.change(screen.getByPlaceholderText("ex: 10000"), {
      target: { value: "10000000" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Créer/ }));
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent(/limit/i);
  });

  it("emits patch (no resource/fmt) in edit mode", () => {
    const onSubmit = vi.fn();
    render(
      <ScheduledExportForm
        mode="edit"
        initial={{
          id: "abc",
          session_id: "sid",
          cron: "0 6 * * *",
          resource: "orphans",
          fmt: "csv",
          params: { bot_family: "googlebot", limit: 100 },
          enabled: true,
          last_run_at: null,
          last_job_id: null,
          next_run_at: null,
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z",
        }}
        onSubmit={onSubmit}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /Mettre à jour/ }));
    expect(onSubmit).toHaveBeenCalledTimes(1);
    const patch = onSubmit.mock.calls[0]![0];
    expect(patch).not.toHaveProperty("resource");
    expect(patch).not.toHaveProperty("fmt");
    expect(patch).toMatchObject({ cron: "0 6 * * *", enabled: true });
  });
});
