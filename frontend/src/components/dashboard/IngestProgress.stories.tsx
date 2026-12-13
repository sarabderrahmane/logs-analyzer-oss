/* eslint-disable @typescript-eslint/no-explicit-any */
import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { useEffect } from "react";

import { IngestProgress } from "./IngestProgress";

/**
 * Pour démontrer les états sans avoir un vrai SSE, on patch globalement
 * `window.EventSource` dans une story dédiée (à ne pas utiliser ailleurs).
 */
function withFakeStream(state: "queued" | "running" | "done" | "failed") {
  return function StoryWrapper() {
    useEffect(() => {
      const real = window.EventSource;
      class FakeES {
        onerror: ((e: Event) => void) | null = null;
        listeners: Record<string, ((e: MessageEvent) => void)[]> = {};
        constructor(public url: string) {
          // simulate an immediate "update" event
          setTimeout(() => {
            const job = {
              id: "demo",
              session_id: null,
              kind: "ingest",
              state,
              progress_pct:
                state === "queued"
                  ? 0
                  : state === "running"
                    ? 47
                    : state === "done"
                      ? 100
                      : 30,
              hits_processed: state === "done" ? 21930 : 9120,
              error: state === "failed" ? "DuckDB index build failed" : null,
              file_name: "logs.gz",
              file_path: null,
              created_at: "",
              updated_at: "",
            };
            (this.listeners.update ?? []).forEach((cb) =>
              cb({ data: JSON.stringify(job) } as MessageEvent),
            );
          }, 50);
        }
        addEventListener(name: string, cb: (e: MessageEvent) => void) {
          (this.listeners[name] ??= []).push(cb);
        }
        close() {}
      }
      (window as any).EventSource = FakeES;
      return () => {
        (window as any).EventSource = real;
      };
    }, []);
    return (
      <div className="w-[480px]">
        <IngestProgress jobId="00000000-1111-2222-3333-444444444444" />
      </div>
    );
  };
}

const meta: Meta<typeof IngestProgress> = {
  title: "dashboard/IngestProgress",
  component: IngestProgress,
  parameters: { layout: "padded" },
  args: { jobId: "demo" },
};

export default meta;

type Story = StoryObj<typeof IngestProgress>;

export const Queued: Story = { render: withFakeStream("queued") };
export const Running: Story = { render: withFakeStream("running") };
export const Done: Story = { render: withFakeStream("done") };
export const Failed: Story = { render: withFakeStream("failed") };
