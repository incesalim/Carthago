import { describe, expect, it } from "vitest";
import { compact } from "./admin-format";

describe("compact", () => {
  it("scales through k, M and B", () => {
    expect(compact(950)).toBe("950");
    expect(compact(1_234)).toBe("1.2k");
    expect(compact(150_000)).toBe("150k");
    expect(compact(2_100_000)).toBe("2.1M");
    expect(compact(38_000_000)).toBe("38M");
    // Live D1 reads were 2.77 billion a day: never print "2767M".
    expect(compact(2_767_000_000)).toBe("2.8B");
    expect(compact(10_038_000_000)).toBe("10B");
  });
});
