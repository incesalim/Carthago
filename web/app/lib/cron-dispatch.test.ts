import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it, vi } from "vitest";
import { CRON_WORKFLOWS, dispatchForCron } from "./cron-dispatch";

const NEWS = "35 5-17 * * MON-FRI";

describe("dispatchForCron", () => {
  it("starts the cron's workflow on master", async () => {
    for (const [cron, file] of Object.entries(CRON_WORKFLOWS)) {
      const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
      await dispatchForCron(cron, "t", send);
      const [url, init] = send.mock.calls[0];
      expect(url.endsWith(`/${file}/dispatches`)).toBe(true);
      expect(JSON.parse(init.body)).toEqual({ ref: "master" });
    }
  });
  it("throws on a refusal, a missing token and an unknown cron, so the run shows as failed", async () => {
    await expect(dispatchForCron(NEWS, "t", vi.fn().mockResolvedValue(new Response("no", { status: 403 })))).rejects.toThrow("403");
    await expect(dispatchForCron(NEWS, undefined, vi.fn())).rejects.toThrow("not set");
    await expect(dispatchForCron("1 1 1 1 1", "t", vi.fn())).rejects.toThrow("no workflow");
  });
  it("covers every cron in wrangler.jsonc, and every workflow file exists", () => {
    const config = readFileSync(join(process.cwd(), "wrangler.jsonc"), "utf8");
    const crons = JSON.parse(/"crons":\s*(\[[^\]]*\])/.exec(config)![1]);
    expect(Object.keys(CRON_WORKFLOWS).sort()).toEqual([...crons].sort());
    for (const file of Object.values(CRON_WORKFLOWS)) {
      expect(existsSync(join(process.cwd(), "..", ".github", "workflows", file))).toBe(true);
    }
  });
});
