import { describe, expect, it } from "vitest";
import { toBook } from "./non-bank";

const row = (sector_code: string, month: number, assets: number | null, credit: number | null) => ({ sector_code, year: 2026, month, assets, credit, equity: null });

describe("non-bank book", () => {
  const b = toBook(
    [row("leasing", 9, 60, 40), row("factoring", 9, 30, 30), row("financing", 9, 10, 10), row("leasing", 10, 70, 50), row("factoring", 10, 30, 30)],
    [{ year: 2026, month: 9, assets: 900, credit: 720 }, { year: 2026, month: 10, assets: 900, credit: 700 }],
  );

  it("shares the total with the banks'", () => {
    expect(b.share.assets).toEqual([{ period: "2026-09", value: 10 }]);
    expect(b.share.credit).toEqual([{ period: "2026-09", value: 10 }]);
  });

  it("gives no total for a month a sector did not report", () => {
    expect(b.total.assets.map((p) => p.value)).toEqual([100, null]);
    expect(b.sectors.assets.financing[1].value).toBeNull();
  });

  it("keeps an unreported field null, never zero", () => {
    expect(b.total.equity[0].value).toBeNull();
  });
});
