import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  createExportJob,
  deleteExportJob,
  retryExportJob,
} from "./exportJobs";

describe("exportJobs client", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function okJson<T>(value: T): Response {
    return {
      ok: true,
      json: async () => value,
    } as Response;
  }

  it("creates export jobs with resource, format and params", async () => {
    fetchMock.mockResolvedValueOnce(
      okJson({
        job_id: "job-1",
        session_id: "session-1",
        resource: "top-urls",
        format: "csv",
        file_name: "top-urls.csv",
        state: "queued",
        poll_url: "/api/v1/jobs/job-1",
        stream_url: "/api/v1/jobs/job-1/stream",
        download_url: "/api/v1/sessions/session-1/exports/job-1/download",
      }),
    );

    await createExportJob("session-1", {
      resource: "top-urls",
      format: "csv",
      params: { section: "produits", status_min: 400 },
    });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain("/api/v1/sessions/session-1/exports?");
    expect(url).toContain("resource=top-urls");
    expect(url).toContain("format=csv");
    expect(url).toContain("section=produits");
    expect(url).toContain("status_min=400");
    expect(init.method).toBe("POST");
  });

  it("retries failed export jobs", async () => {
    fetchMock.mockResolvedValueOnce(
      okJson({
        job_id: "job-2",
        session_id: "session-1",
        resource: "top-urls",
        format: "csv",
        file_name: "top-urls.csv",
        state: "queued",
        poll_url: "/api/v1/jobs/job-2",
        stream_url: "/api/v1/jobs/job-2/stream",
        download_url: "/api/v1/sessions/session-1/exports/job-2/download",
      }),
    );

    await retryExportJob("session-1", "job-1");

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/sessions/session-1/exports/job-1/retry");
    expect(init.method).toBe("POST");
  });

  it("deletes export jobs", async () => {
    fetchMock.mockResolvedValueOnce({ ok: true } as Response);

    await deleteExportJob("session-1", "job-1");

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/sessions/session-1/exports/job-1");
    expect(init.method).toBe("DELETE");
  });
});
