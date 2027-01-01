import { describe, expect, it, vi } from "vitest";
import { dispatchNewsFeed } from "./news-dispatch";

describe("dispatchNewsFeed", () => {
  it("starts the workflow on master", async () => {
    const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    await dispatchNewsFeed("t", send);
    const [url, init] = send.mock.calls[0];
    expect(url).toMatch(/refresh-news-feed\.yml\/dispatches$/);
    expect(JSON.parse(init.body)).toEqual({ ref: "master" });
  });
  it("throws on a refusal and on a missing token, so the run shows as failed", async () => {
    await expect(dispatchNewsFeed("t", vi.fn().mockResolvedValue(new Response("no", { status: 403 })))).rejects.toThrow("403");
    await expect(dispatchNewsFeed(undefined, vi.fn())).rejects.toThrow("not set");
  });
});
