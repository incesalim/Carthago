import { existsSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { BANK_MARKS } from "./bank-marks";
import { BANK_NAMES } from "./bank_names";

const LOGOS = fileURLToPath(new URL("../../public/logos/", import.meta.url));

describe("bank marks", () => {
  it("every bank we name has a square mark", () => {
    const missing = Object.keys(BANK_NAMES).filter((t) => !BANK_MARKS.has(t));
    expect(missing).toEqual([]);
  });
  it("every listed mark has its PNG on disk, and no PNG is unlisted", () => {
    for (const t of BANK_MARKS) expect(existsSync(`${LOGOS}${t}.png`), t).toBe(true);
    const onDisk = readdirSync(LOGOS).filter((f) => f.endsWith(".png")).map((f) => f.slice(0, -4));
    expect(onDisk.filter((t) => !BANK_MARKS.has(t))).toEqual([]);
  });
});
