import { describe, expect, it } from "vitest";
import type { PlRow } from "./audit";
import { buildInterestFlow, buildWaterfall } from "./pl-shape";
import { buildProfitBridge } from "./profit-bridge";

const R = (h: string, amount: number, name = h): PlRow => ({ item_order: 0, hierarchy: h, item_name: name, footnote: null, amount });

// A filing on the standard template, expenses stored positive.
const rows: PlRow[] = [
  R("I.", 1000), R("1.1", 600), R("1.5", 300), R("1.2", 100),
  R("II.", 700), R("2.1", 500), R("2.2", 200),
  R("III.", 300), R("IV.", 80), R("V.", 5), R("VI.", -30), R("VII.", 20),
  R("VIII.", 375), R("IX.", 50), R("X.", 5), R("XI.", 40), R("XII.", 60),
  R("XIII.", 220), R("XVI.", 10, "Net parasal pozisyon kârı"), R("XVII.", 230),
  R("XVIII.", 70), R("XIX.", 160), R("XXV.", 160),
].map((r, i) => ({ ...r, item_order: i }));

describe("buildProfitBridge", () => {
  const bridge = buildProfitBridge(buildWaterfall(rows), buildInterestFlow(rows))!;
  const ids = bridge.columns.map((c) => c.id);

  it("merges the waterfall into one ordered bridge ending tax → net profit", () => {
    expect(ids).toEqual([
      "interest_income", "interest_expense", "nii", "net_fees", "other_income", "gross_op",
      "provisions", "personnel", "other_opex", "net_op", "other_items", "tax", "net_profit",
    ]);
  });

  it("nets dividend, trading and other income into one column", () => {
    expect(bridge.columns.find((c) => c.id === "other_income")!.value).toBe(5 - 30 + 20);
    expect(bridge.columns.find((c) => c.id === "provisions")!.value).toBe(-55);
  });

  it("runs every step into the next subtotal and lands on filed net profit", () => {
    const at = (id: string) => bridge.columns.find((c) => c.id === id)!;
    expect(at("other_opex").to).toBe(at("net_op").value);
    expect(at("tax").to).toBe(160);
    expect(at("net_profit").value).toBe(160);
  });

  it("stacks the interest columns by source and destination", () => {
    const inc = bridge.columns[0].segments!;
    expect(inc.reduce((s, x) => s + x.value, 0)).toBe(1000);
    expect(inc[0].label).toBe("Loans");
    expect(bridge.columns[1].segments!.reduce((s, x) => s + x.value, 0)).toBe(700);
  });

  it("computes the lead facts from the same columns", () => {
    expect(bridge.facts.expensePer100).toBeCloseTo(70);
    expect(bridge.facts.feesCoverCosts).toBeCloseTo(80);
    expect(bridge.facts.taxRate).toBeCloseTo((70 / 230) * 100);
  });

  it("is null when the waterfall does not reconcile", () => {
    const broken = rows.map((r) => (r.hierarchy === "VIII." ? { ...r, amount: 999 } : r));
    expect(buildProfitBridge(buildWaterfall(broken), buildInterestFlow(broken))).toBeNull();
  });
});
