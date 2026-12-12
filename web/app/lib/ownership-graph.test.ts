import { describe, expect, it } from "vitest";
import { buildOwnershipGraph } from "./ownership-graph";

const row = (bank_ticker: string, item: "shareholder" | "subsidiary", holder: string, ratio_pct: number) => ({
  bank_ticker, item, seq: 1, holder, share_tl: null, ratio_pct, voting_pct: null,
  as_of: "2026-12-01", currency: null, activity: null, relation: null,
});

describe("buildOwnershipGraph — residual 'Diğer' rows", () => {
  it("never turns a labelled 'Diğer (Other)' row into a shared entity", () => {
    const g = buildOwnershipGraph([
      row("AAA", "subsidiary", "Diğer (Other)", 3),
      row("BBB", "subsidiary", "Diğer (Other)", 4),
      row("AAA", "shareholder", "DİĞER", 40),
      row("BBB", "shareholder", "Diğer (Other)", 30),
    ] as Parameters<typeof buildOwnershipGraph>[0]);
    expect(g.sharedHolders).toHaveLength(0);
    const aaa = g.banks.find((b) => b.ticker === "AAA")!;
    expect(aaa.subs[0].isOther).toBe(true);
    expect(aaa.subs[0].label).toBe("Other subsidiaries");
    expect(aaa.holders[0].label).toBe("Other shareholders, not named");
  });

  it("still links a real entity held by two banks", () => {
    const g = buildOwnershipGraph([
      row("AAA", "subsidiary", "Kredi Kayıt Bürosu A.Ş.", 9),
      row("BBB", "subsidiary", "Kredi Kayıt Bürosu A.Ş.", 9),
    ] as Parameters<typeof buildOwnershipGraph>[0]);
    expect(g.sharedHolders).toHaveLength(1);
  });
});
