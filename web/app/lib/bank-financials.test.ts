import { describe, expect, it } from "vitest";
import { balanceSheetLead, type RealRead } from "./bank-financials";

const rr = (nominal: number, cpi: number | null, real: number | null): RealRead => ({ nominal, cpi, real, verdict: null });

describe("balanceSheetLead", () => {
  const ta = rr(28.0, 29.7, -1.3);
  const loans = rr(38.5, 29.7, 7.5);
  const deps = rr(31.3, 29.7, 1.2);

  it("writes English by default", () => {
    expect(balanceSheetLead(ta, loans, deps)).toBe(
      "Nominally +28.0%, but with CPI at 29.7% that is −1.3% real — loans +7.5% real while deposits +1.2% real.",
    );
  });

  it("writes Turkish with the percent sign first and a decimal comma", () => {
    expect(balanceSheetLead(ta, loans, deps, "tr")).toBe(
      "Bilanço nominal olarak +%28,0; yıllık TÜFE %29,7 ile reel −%1,3. Krediler reel +%7,5, mevduat reel +%1,2.",
    );
  });

  it("says the deflator is missing rather than guessing", () => {
    expect(balanceSheetLead(rr(10, null, null), null, null, "tr")).toContain("TÜFE verisi henüz yok");
  });
});
