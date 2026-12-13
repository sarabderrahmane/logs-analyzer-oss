import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, act } from "@testing-library/react";

import { IngestProgress } from "./IngestProgress";

// We capture the streamJob handlers and drive them manually so that
// the test stays pure — no real EventSource, no setTimeout dance.

type Handlers = {
  onUpdate?: (j: import("@/lib/api").Job) => void;
  onTerminal?: (j: import("@/lib/api").Job) => void;
};

const handlers: Handlers = {};
const closeMock = vi.fn();

vi.mock("@/lib/api", async () => {
  return {
    streamJob: (
      _id: string,
      onUpdate: (j: unknown) => void,
      onTerminal?: (j: unknown) => void,
    ) => {
      handlers.onUpdate = onUpdate as Handlers["onUpdate"];
      handlers.onTerminal = onTerminal as Handlers["onTerminal"];
      return { close: closeMock };
    },
  };
});

const baseJob = {
  id: "j1",
  session_id: null,
  kind: "ingest",
  state: "queued" as const,
  progress_pct: 0,
  hits_processed: 0,
  error: null,
  file_name: null,
  file_path: null,
  created_at: "",
  updated_at: "",
};

describe("<IngestProgress>", () => {
  beforeEach(() => {
    handlers.onUpdate = undefined;
    handlers.onTerminal = undefined;
    closeMock.mockReset();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("starts in queued state with 0%", () => {
    render(<IngestProgress jobId="j1" />);
    expect(screen.getByText("En file d'attente")).toBeInTheDocument();
    expect(screen.getByText("0%")).toBeInTheDocument();
  });

  it("updates progress on stream events", () => {
    render(<IngestProgress jobId="j1" />);
    act(() => {
      handlers.onUpdate?.({ ...baseJob, state: "running", progress_pct: 47 });
    });
    expect(screen.getByText("47%")).toBeInTheDocument();
    expect(screen.getByText("Ingestion en cours")).toBeInTheDocument();
  });

  it("formats hits in fr-FR locale", () => {
    render(<IngestProgress jobId="j1" />);
    act(() => {
      handlers.onUpdate?.({
        ...baseJob,
        state: "running",
        progress_pct: 50,
        hits_processed: 12345,
      });
    });
    // 12 345 ou 12 345 avec NBSP. On vérifie via includes pour rester
    // tolérant aux variantes d'espace insécable.
    const text = screen.getByText(/hits ingérés/).parentElement?.textContent;
    expect(text).toMatch(/12.345/);
  });

  it("calls onDone when state becomes done", () => {
    const onDone = vi.fn();
    render(<IngestProgress jobId="j1" onDone={onDone} />);
    const done = { ...baseJob, state: "done" as const, progress_pct: 100 };
    act(() => {
      handlers.onUpdate?.(done);
      handlers.onTerminal?.(done);
    });
    expect(onDone).toHaveBeenCalledTimes(1);
    expect(onDone).toHaveBeenCalledWith(done);
  });

  it("displays error and calls onFailed when state becomes failed", () => {
    const onFailed = vi.fn();
    render(<IngestProgress jobId="j1" onFailed={onFailed} />);
    const failed = {
      ...baseJob,
      state: "failed" as const,
      progress_pct: 30,
      error: "boom",
    };
    act(() => {
      handlers.onUpdate?.(failed);
      handlers.onTerminal?.(failed);
    });
    expect(onFailed).toHaveBeenCalledTimes(1);
    expect(screen.getByText("boom")).toBeInTheDocument();
    expect(screen.getByText("Échec")).toBeInTheDocument();
  });

  it("closes the stream on unmount", () => {
    const { unmount } = render(<IngestProgress jobId="j1" />);
    unmount();
    expect(closeMock).toHaveBeenCalled();
  });
});
