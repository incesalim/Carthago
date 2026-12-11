import { describe, it, expect } from "vitest";
import {
  bandOf,
  bankFlags,
  engineGate,
  peerBands,
  peerRead,
  peerStat,
  realGrowth,
  risingStreak,
  PEER_FIELDS,
} from "./bank-brief";
import type { BankMetricRow } from "./heatmap";

const row = (t: string, over: Partial<BankMetricRow>): BankMetricRow =>
  ({
    bank_ticker: t,
    period: "2026Q1",
    total_assets: null, npl_ratio: null, stage2_share: null, npl_coverage: null,
    provision_intensity: null, cost_of_risk: null, roe: null, roa: null, nim: null,
    ppop_ratio: null, loan_yield: null, deposit_cost: null, spread: null, cost_income: null,
    cet1: null, car: null, lcr: null, fx_nop: null, repricing_gap_1y: null, pb: null, pe: null,
    ...over,
  }) as BankMetricRow;

/** A 10-bank field on CAR (stored in percentage POINTS). */
const field = [
  row("A", { car: 12.3 }), row("B", { car: 13.4 }), row("C", { car: 15.3 }),
  row("D", { car: 16.0 }), row("E", { car: 16.9 }), row("F", { car: 17.1 }),
  row("G", { car: 19.0 }), row("H", { car: 22.0 }), row("I", { car: 40.7 }),
  row("J", { car: 85.2 }),
];

describe("peerStat", () => {
  const spec = PEER_FIELDS.find((f) => f.key === "car")!;

  it("ranks direction-aware and reports the field's shape", () => {
    const s = peerStat(field, "C", "2026Q1", spec)!;
    expect(s.value).toBe(15.3);
    expect(s.n).toBe(10);
    expect(s.rank).toBe(8); // higher CAR is better: only A, B are worse
    expect(s.min).toBe(12.3);
    expect(s.max).toBe(85.2);
    expect(s.median).toBeCloseTo(17.0, 5); // (16.9 + 17.1) / 2
  });

  it("scales fractions to percent (npl 0.0173 → 1.73)", () => {
    const npl = PEER_FIELDS.find((f) => f.key === "npl_ratio")!;
    const rows = Array.from({ length: 9 }, (_, i) => row(`X${i}`, { npl_ratio: 0.02 + i / 1000 }));
    rows.push(row("ME", { npl_ratio: 0.0173 }));
    const s = peerStat(rows, "ME", "2026Q1", npl)!;
    expect(s.value).toBeCloseTo(1.73, 5);
    expect(s.rank).toBe(1); // lower NPL is better
  });

  it("returns null when the field is too thin to rank against", () => {
    expect(peerStat(field.slice(0, 3), "A", "2026Q1", spec)).toBeNull();
  });

  // The defect this guards: the field used to be the whole licensed universe.
  // Development & investment banks take no deposits and run CAR up to ~85%, so
  // they dragged the median up and every large deposit bank read "below the
  // field" while sitting at its true peers' median.
  it("ranks a deposit bank against deposit banks, not development banks", () => {
    const deposits = [
      row("AKBNK", { car: 15.3 }), row("ISCTR", { car: 15.1 }), row("YKBNK", { car: 15.5 }),
      row("GARAN", { car: 16.0 }), row("DENIZ", { car: 15.9 }), row("TEB", { car: 15.2 }),
      row("SKBNK", { car: 14.8 }), row("FIBA", { car: 16.4 }), row("ANADOLU", { car: 15.7 }),
    ];
    const devInv = [
      row("TSKB", { car: 40.7 }), row("EXIM", { car: 60.1 }), row("KLNMA", { car: 85.2 }),
    ];
    const s = peerStat([...deposits, ...devInv], "AKBNK", "2026Q1", spec)!;

    expect(s.universe).toBe("deposit banks");
    expect(s.n).toBe(9); // the dev banks are not in the field
    expect(s.max).toBe(16.4); // NOT 85.2
    expect(s.median).toBeCloseTo(15.5, 5); // NOT dragged up by the dev banks
  });

  it("falls back to the whole field, and says so, when a class is too thin", () => {
    // Only three development banks file — ranking 1-of-3 is noise, so the wider
    // field is the honest context. The label has to change with it.
    const s = peerStat(
      [
        row("TSKB", { car: 40.7 }), row("EXIM", { car: 60.1 }), row("KLNMA", { car: 85.2 }),
        ...Array.from({ length: 8 }, (_, i) => row(`AK${i}`, { car: 15 + i / 10 })),
      ],
      "TSKB",
      "2026Q1",
      spec,
    )!;
    expect(s.universe).toBe("all banks");
    expect(s.n).toBe(11);
  });

  it("returns null when this bank has no value", () => {
    expect(peerStat(field, "MISSING", "2026Q1", spec)).toBeNull();
  });
});

describe("engineGate", () => {
  const full = (p: string) => row("Z", { period: p, spread: 0.064, roe: 0.27 });

  it("is ready when the TTM metrics resolved", () => {
    const g = engineGate([full("2025Q2"), full("2025Q3"), full("2025Q4"), full("2026Q1")]);
    expect(g.ready).toBe(true);
    expect(g.reason).toBeNull();
  });

  it("explains itself for a bank with too little history (the Colendi case)", () => {
    const rows = ["2025Q2", "2025Q3", "2025Q4", "2026Q1"].map((p) =>
      row("NEW", { period: p, spread: null, roe: null, nim: 0.0626 }),
    );
    const g = engineGate(rows);
    expect(g.ready).toBe(false);
    expect(g.filings).toBe(4);
    expect(g.firstPeriod).toBe("2025Q2");
    expect(g.reason).toContain("has filed 4 quarters");
    expect(g.reason).toContain("Q2 2025");
  });

  // A development/investment bank (TSKB, KLNMA) takes no deposits, so it has no
  // deposit cost and no spread BY CONSTRUCTION. Gating the section on `spread`
  // suppressed its entire ladder — a perfectly good ROE included — and then told
  // the reader the filings were missing when 34 quarters were on file.
  it("keeps the ladder for a bank that takes no deposits, and says why the spread is absent", () => {
    const rows = ["2025Q2", "2025Q3", "2025Q4", "2026Q1"].map((p) =>
      row("TSKB", { period: p, spread: null, deposit_cost: null, deposits_stock: 0, roe: 0.266, nim: 0.05 }),
    );
    const g = engineGate(rows);
    expect(g.ready).toBe(true);
    expect(g.reason).toBeNull();
    expect(g.fundingNote).toContain("takes no deposits");
    // and it must NOT claim our data is missing — that was the false statement
    expect(g.fundingNote).not.toContain("we hold no deposits line");
  });

  it("distinguishes a real deposits gap from a bank that takes none", () => {
    const rows = ["2025Q2", "2025Q3", "2025Q4", "2026Q1"].map((p) =>
      row("GAP", { period: p, spread: null, deposits_stock: null, roe: 0.2 }),
    );
    const g = engineGate(rows);
    expect(g.ready).toBe(true);
    expect(g.fundingNote).toContain("we hold no deposits line");
  });

  it("leaves no funding note when the spread resolved normally", () => {
    const g = engineGate([full("2025Q4"), full("2026Q1")]);
    expect(g.ready).toBe(true);
    expect(g.fundingNote).toBeNull();
  });

  // The panel excludes Takasbank by design (heatmap.ts `ensure`), so its Desk
  // once said "This bank has filed 0 quarters" while the same page's Financials
  // tab showed 17 audited quarters. The gate must never repeat that sentence.
  it("does not claim a peer-excluded bank never filed (the TAKAS case)", () => {
    const g = engineGate([], { auditedQuarters: 17, peerExcluded: true });
    expect(g.ready).toBe(false);
    expect(g.reason).toContain("17 audited quarters are on file");
    expect(g.reason).toContain("excluded from the peer ratio panel");
    expect(g.reason).not.toContain("has filed 0 quarters");
  });

  it("says the panel is the gap — not the filings — for an unexcluded bank the panel missed", () => {
    const g = engineGate([], { auditedQuarters: 6 });
    expect(g.ready).toBe(false);
    expect(g.reason).toContain("6 audited quarters are on file");
    expect(g.reason).toContain("ratio panel holds no rows");
  });

  it("still reports genuinely absent filings as absent", () => {
    const g = engineGate([], { auditedQuarters: 0 });
    expect(g.ready).toBe(false);
    expect(g.reason).toContain("has filed 0 quarters");
  });
});

describe("bankFlags", () => {
  const base = {
    car: null, carQoq: null, carRank: null, assetsQoqPct: null, roe: null, cpi12m: null,
    npl: null, nplRises: 0, nplMedian: null, stage2Share: null, costIncome: null,
    filings: 13, lcr: null, ldr: null,
  };

  it("flags a capital step-down when the buffer is thin (Ziraat)", () => {
    const f = bankFlags({ ...base, car: 15.3, carQoq: -3.4, assetsQoqPct: 2.8, carRank: { rank: 24, n: 34 } });
    const flag = f.find((x) => x.id === "car-step")!;
    expect(flag.kind).toBe("flag");
    expect(flag.detail).toContain("3.4pp");
    expect(flag.detail).toContain("3.3pp buffer");
    expect(flag.rule).toContain("falls more than 1 point in a quarter");
  });

  it("does NOT flag a big CAR drop when the buffer is fat — it notes it (Colendi)", () => {
    const f = bankFlags({ ...base, car: 40.7, carQoq: -21.0, assetsQoqPct: 16.0 });
    expect(f.find((x) => x.id === "car-step")).toBeUndefined();
    const note = f.find((x) => x.id === "car-normalise")!;
    expect(note.kind).toBe("note");
    expect(note.detail).toContain("28.7pp of buffer remains");
  });

  it("flags a real-terms loss on equity, deflated not subtracted", () => {
    const f = bankFlags({ ...base, roe: 27.0, cpi12m: 32.1 });
    const flag = f.find((x) => x.id === "real-roe")!;
    // (1.270 / 1.321) − 1 = −3.86%. This test previously asserted "5.1pp", which
    // is 27.0 − 32.1 — the g−π shortcut real-terms.ts:19-22 measures at 1.2-1.8pp
    // adrift around this CPI, and which real-terms.test.ts already asserts must
    // NOT be used. The test was pinning the bug.
    expect(flag.detail).toContain("−3.9% in real terms");
    expect(flag.detail).not.toContain("5.1pp");
    expect(flag.rule).toContain("deflated by 12-month average inflation");
  });

  it("does not fire when the deflated return is positive but the subtraction is negative", () => {
    // The boundary the two forms disagree on: roe < cpi numerically, yet
    // (1+roe)/(1+cpi) − 1 is still negative — so both agree here. The real guard
    // is that the magnitude printed is the deflated one, above.
    expect(bankFlags({ ...base, roe: 35.0, cpi12m: 32.1 }).find((x) => x.id === "real-roe"))
      .toBeUndefined();
  });

  it("flags NPL drift only from four consecutive rises", () => {
    expect(bankFlags({ ...base, npl: 1.73, nplRises: 3 }).find((x) => x.id === "npl-drift")).toBeUndefined();
    const f = bankFlags({ ...base, npl: 1.73, nplRises: 6, nplMedian: 2.62, stage2Share: 7.7 });
    const flag = f.find((x) => x.id === "npl-drift")!;
    expect(flag.detail).toContain("The field median is 2.62%.");
    expect(flag.detail).toContain("7.7%");
  });

  it("flags a bank spending more than it earns", () => {
    const f = bankFlags({ ...base, costIncome: 135.6, filings: 4 });
    expect(f.find((x) => x.id === "below-breakeven")!.detail).toContain("₺1.36 of costs for every ₺1");
  });

  it("reports liquidity as clear rather than silent", () => {
    const f = bankFlags({ ...base, lcr: 176, ldr: 86 });
    const ok = f.find((x) => x.id === "liquidity")!;
    expect(ok.kind).toBe("ok");
    expect(ok.rule).toContain("neither did");
  });
});

describe("phrases and maths", () => {
  it("bands a rank", () => {
    expect(bandOf(2, 36)).toBe("top quartile");
    expect(bandOf(30, 36)).toBe("bottom quartile");
  });

  it("counts a terminal rising streak", () => {
    expect(risingStreak([1.5, 1.6, 1.66, 1.73])).toBe(3);
    expect(risingStreak([1.8, 1.6, 1.66, 1.73])).toBe(2);
    expect(risingStreak([1.9, 1.8])).toBe(0);
  });

  it("deflates growth rather than subtracting it", () => {
    // Ziraat: loans +44.7% nominal with CPI 32.1% → +9.5% real, not +12.6pp.
    expect(realGrowth(44.7, 32.1)).toBeCloseTo(9.54, 1);
    // Deposits +31.7% nominal → a whisker below flat.
    expect(realGrowth(31.7, 32.1)).toBeCloseTo(-0.3, 1);
  });

  it("writes the capital read from the buffer, not by hand", () => {
    const s = { value: 15.3, median: 17.0, min: 12.3, max: 85.2, rank: 24, n: 34, universe: "all banks" };
    // Descriptive only (2026-12-11): the buffer as a figure, no "thinnest" verdict.
    expect(peerRead("car", s, { buffer: 3.3 })).toBe("24th of 34 banks. 3.3pp over the 12% target ratio.");
    expect(peerRead("car", { ...s, value: 40.7, rank: 3 }, { buffer: 28.7 })).toContain("28.7pp over");
  });

  it("states the real ROE as a Fisher percent, not a gap to inflation", () => {
    // Akbank, Q3 2026: ROE 20.8% against 31.2% CPI is −7.9% real, which is not
    // "7.9pp under inflation" (the gap in points is 10.4).
    const s = { value: 20.8, median: 22.6, min: 0, max: 50, rank: 13, n: 23, universe: "deposit banks" };
    expect(peerRead("roe", s, { realRoe: -7.9 })).toBe("13th of 23 deposit banks — 1.8pp under the median. Real return −7.9%.");
  });

  it("reads a zero gap as at the median, not 0.0pp above", () => {
    const s = { value: 53.1, median: 53.1, min: 20, max: 140, rank: 12, n: 23, universe: "deposit banks" };
    expect(peerRead("cost_income", s, {})).toBe("12th of 23 deposit banks. At the median.");
    expect(peerRead("roe", { ...s, value: 22.6, median: 22.6 }, {})).toBe("12th of 23 deposit banks — at the median.");
  });
});

// The peer read now states the filing age as a figure; the build-out judgement
// lives only on the flag, which names the window it applies.
describe("the build-out guard", () => {
  const base = {
    car: null, carQoq: null, carRank: null, assetsQoqPct: null, roe: null, cpi12m: null,
    npl: null, nplRises: 0, nplMedian: null, stage2Share: null, costIncome: null,
    filings: 13, lcr: null, ldr: null,
  };
  const s = { value: 118.0, median: 42.0, min: 28.0, max: 140.0, rank: 33, n: 34, universe: "all banks" };

  it("states a young bank's filing age", () => {
    expect(peerRead("cost_income", s, { filings: 4 })).toContain("Costs exceed income after 4 quarters of filings.");
    expect(bankFlags({ ...base, costIncome: 118, filings: 4 }).find((x) => x.id === "below-breakeven")!.detail).toContain("within the build-out window");
  });

  it("does NOT call a mature bank's bad year a build-out", () => {
    // The guard fired on cost_income > 100 alone, so a bank twenty quarters old
    // having one loss-making quarter was told it was still finding its feet.
    const read = peerRead("cost_income", s, { filings: 20 });
    expect(read).not.toContain("build-out");
    expect(read).toContain("after 20 quarters of filings");
    expect(bankFlags({ ...base, costIncome: 118, filings: 20 }).find((x) => x.id === "below-breakeven")!.detail).toContain("past the build-out window");
  });

  it("says only that costs exceed income when the age is unknown", () => {
    expect(peerRead("cost_income", s, {})).toBe("33rd of 34 banks. Costs exceed income.");
  });
});

describe("peerBands", () => {
  // Ten deposit banks (state/private codes) plus ME, across two quarters.
  const deposit = ["ZIRAAT", "HALKB", "VAKBN", "AKBNK", "ISCTR", "YKBNK", "SKBNK", "ANADOLU", "FIBA"];
  const q = (period: string, bump: number) => [
    ...deposit.map((t, i) => row(t, { period, car: 14 + i + bump })),
    row("EXIMBANK_LIKE", { period, car: 85 }), // not a deposit bank: outside the band
  ];

  it("bands the class quarter by quarter, leaving the bank out of its own band", () => {
    const panel = [...q("2025Q4", 0), ...q("2026Q1", 1), row("GARAN", { period: "2025Q4", car: 99 }), row("GARAN", { period: "2026Q1", car: 99 })];
    // GARAN is a private deposit bank; its 99 must not move the band.
    const b = peerBands(panel, "GARAN", "car", 1, 8)!;
    expect(b.universe).toBe("deposit banks");
    expect(b.rows.map((r) => r.period)).toEqual(["2025Q4", "2026Q1"]);
    const [q4, q1] = b.rows;
    expect(q4.n).toBe(9);
    expect(q4.mid).toBeCloseTo(18); // median of 14..22
    expect(q4.lo).toBeCloseTo(16);
    expect(q4.hi).toBeCloseTo(20);
    expect(q1.mid).toBeCloseTo(19);
  });

  it("gives a quarter with too few peers a null band, not a band of three", () => {
    const panel = [
      ...q("2026Q1", 0),
      ...deposit.slice(0, 3).map((t) => row(t, { period: "2025Q4", car: 15 })),
      row("GARAN", { period: "2025Q4", car: 16 }),
      row("GARAN", { period: "2026Q1", car: 16 }),
    ];
    const b = peerBands(panel, "GARAN", "car", 1, 8)!;
    expect(b.rows[0]).toMatchObject({ period: "2025Q4", lo: null, mid: null, hi: null, n: 3 });
    expect(b.rows[1].mid).not.toBeNull();
  });

  it("returns null when no quarter can be banded or the bank has no rows", () => {
    expect(peerBands(field, "C", "car", 1, 50)).toBeNull();
    expect(peerBands(field, "NOPE", "car", 1)).toBeNull();
  });

  it("scales fractions like peerStat", () => {
    const panel = [...deposit.map((t, i) => row(t, { npl_ratio: 0.02 + i / 1000 })), row("GARAN", { npl_ratio: 0.01 })];
    expect(peerBands(panel, "GARAN", "npl_ratio", 100, 8)!.rows[0].mid).toBeCloseTo(2.4);
  });
});
