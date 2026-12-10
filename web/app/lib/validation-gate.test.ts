import { describe, expect, it, vi } from "vitest";

vi.mock("./db", () => ({ cachedAll: vi.fn(async () => { throw new Error("no table"); }) }));

import { failingPartitions, passesValidationSql } from "./validation-gate";
import { applyValidationGate, type BankMetricRow } from "./heatmap";

describe("validation gate", () => {
  it("degrades to no gate when the table is unreachable", async () => {
    expect((await failingPartitions("unconsolidated", ["stages"])).size).toBe(0);
  });

  it("builds a correlated NOT EXISTS on the aliased partition", () => {
    const sql = passesValidationSql("s", "stages");
    expect(sql).toContain("v.bank_ticker = s.bank_ticker");
    expect(sql).toContain("v.statement = 'stages'");
    expect(sql).toContain("checks_failed > 0");
  });

  it("nulls only the metrics the failing statement feeds", () => {
    const row = {
      bank_ticker: "QNBFB", period: "2025Q3", npl_coverage: 0.062, npl_ratio: 0.03,
      lcr: 140, roe: 0.3, cet1: 12,
    } as unknown as BankMetricRow;
    const other = { ...row, bank_ticker: "AKBNK" } as BankMetricRow;
    applyValidationGate([row, other], new Set(["QNBFB|2025Q3|stages"]));
    expect(row.npl_coverage).toBeNull();
    expect(row.npl_ratio).toBeNull();
    expect(row.lcr).toBe(140);
    expect(row.roe).toBe(0.3);
    expect(other.npl_coverage).toBe(0.062);
  });
});
