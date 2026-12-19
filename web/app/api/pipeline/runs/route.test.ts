import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ list: vi.fn() }));
vi.mock("../../../lib/github", async (orig) => {
  const real = await orig<typeof import("../../../lib/github")>();
  return { ...real, listWorkflowRuns: mocks.list };
});
import { GitHubNotConfigured } from "../../../lib/github";
import { PIPELINE_NODES } from "../../../lib/pipeline-graph";
import { GET } from "./route";

const files = [...new Set(PIPELINE_NODES.flatMap((n) => (n.workflowFile ? [n.workflowFile] : [])))];
const run = (file: string) => ({
  id: 1, name: file, workflowFile: `.github/workflows/${file}`, status: "completed", conclusion: "success",
  event: "schedule", createdAt: "2026-12-19T10:00:00Z", queuedAt: "2026-12-19T10:00:00Z",
  updatedAt: "2026-12-19T10:05:00Z", url: "https://github.com/x",
});

beforeEach(() => {
  vi.resetAllMocks();
  mocks.list.mockImplementation(async (file: string) => ({ file, runs: [run(file)], totalCount: 1 }));
});

describe("public pipeline runs", () => {
  it("reads every graph workflow from its own history, not the repo-wide list", async () => {
    const res = await GET();
    const body = (await res.json()) as { runs: unknown[] };
    expect(mocks.list).toHaveBeenCalledTimes(files.length);
    for (const f of files) expect(mocks.list).toHaveBeenCalledWith(f, 1);
    expect(body.runs).toHaveLength(files.length);
    expect(res.headers.get("Cache-Control")).toBe("public, max-age=300");
  });

  it("keeps the readable workflows when one fails and names the rest", async () => {
    mocks.list.mockImplementation(async (file: string) => {
      if (file === files[0]) throw new Error("GitHub API 500");
      return { file, runs: [run(file)], totalCount: 1 };
    });
    const body = (await (await GET()).json()) as { runs: unknown[]; unreadable: string[] };
    expect(body.runs).toHaveLength(files.length - 1);
    expect(body.unreadable).toEqual([files[0]]);
  });

  it("degrades to neutral badges without a token", async () => {
    mocks.list.mockRejectedValue(new GitHubNotConfigured());
    const res = await GET();
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ configured: false, runs: [] });
  });
});
