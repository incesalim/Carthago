import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ context: vi.fn(), gate: vi.fn() }));
vi.mock("@opennextjs/cloudflare", () => ({ getCloudflareContext: mocks.context }));
vi.mock("@/app/lib/admin-auth", () => ({ requireAdminOr403: mocks.gate }));

import { POST } from "./route";

const call = async (body: unknown = {}) => {
  const res = await POST(new Request("https://x/", { method: "POST", body: JSON.stringify(body) }));
  return { status: res.status, body: await res.json() };
};

describe("purge-cache", () => {
  const list = vi.fn();
  const remove = vi.fn();
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.gate.mockResolvedValue({});
    mocks.context.mockResolvedValue({ env: { NEXT_INC_CACHE_R2_BUCKET: { list, delete: remove } } });
  });

  it("deletes a page of cache objects and hands back the cursor", async () => {
    list.mockResolvedValue({ objects: [{ key: "incremental-cache/b/1.fetch" }], truncated: true, cursor: "c2" });
    expect((await call({ cursor: "c1" })).body).toEqual({ ok: true, deleted: 1, cursor: "c2", done: false });
    expect(list).toHaveBeenCalledWith({ prefix: "incremental-cache/", limit: 1000, cursor: "c1" });
    expect(remove).toHaveBeenCalledWith(["incremental-cache/b/1.fetch"]);
  });

  it("is done on an empty bucket without a delete call", async () => {
    list.mockResolvedValue({ objects: [], truncated: false });
    expect((await call()).body).toEqual({ ok: true, deleted: 0, cursor: null, done: true });
    expect(remove).not.toHaveBeenCalled();
  });

  it("touches nothing for a visitor who is not the admin", async () => {
    mocks.gate.mockResolvedValue({ response: Response.json({}, { status: 403 }) });
    expect((await call()).status).toBe(403);
    expect(list).not.toHaveBeenCalled();
  });
});
