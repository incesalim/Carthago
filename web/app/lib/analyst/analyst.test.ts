/**
 * Phase 2 of the analyst build — the deterministic assembly layer.
 * The decomposition test pins the EXACT numbers from memo B of
 * docs/knowledge/2026-08-04-analyst-feasibility-test.md: if this drifts, the
 * "second question" artifact the whole build exists for is broken.
 */
import { describe, expect, it } from "vitest";

import { buildComparatives } from "./comparator";
import type { Queryable } from "./data";
import {
  buildAnalystSections,
  decomposeCoverage,
  licenceClassOf,
  type CoverageBucket,
} from "./sections";
import { findPlLine, foldTr, trailingAverage, type SeriesBundle } from "./series";

const bucket = (
  group: string,
  gross: number,
  coverage: number,
): CoverageBucket => ({
  group,
  gross,
  provision: gross * coverage,
  share: null,
  coverage,
});

describe("decomposeCoverage — memo B's core table", () => {
  it("reproduces the ŞEKERBANK 2024Q4→2026Q1 split: 13.2pp mix, 8.2pp erosion", () => {
    const then_ = [bucket("III", 17.9, 0.258), bucket("IV", 14.4, 0.279), bucket("V", 67.7, 0.902)];
    const now = [bucket("III", 24.8, 0.218), bucket("IV", 28.5, 0.249), bucket("V", 46.7, 0.767)];
    const d = decomposeCoverage("2024Q4", then_, now);
    expect(d).not.toBeNull();
    expect(d!.coverage_then_pct).toBeCloseTo(69.7, 1);
    expect(d!.coverage_now_pct).toBeCloseTo(48.3, 1);
    expect(d!.counterfactual_now_balances_then_rates_pct).toBeCloseTo(56.5, 1);
    expect(d!.mix_pp).toBeCloseTo(13.2, 1);
    expect(d!.erosion_pp).toBeCloseTo(8.2, 1);
    expect(d!.mix_pp + d!.erosion_pp).toBeCloseTo(d!.total_fall_pp, 1);
  });

  it("is null when coverage rose (nothing to decompose)", () => {
    const then_ = [bucket("III", 10, 0.2), bucket("IV", 10, 0.3), bucket("V", 80, 0.7)];
    const now = [bucket("III", 10, 0.3), bucket("IV", 10, 0.4), bucket("V", 80, 0.9)];
    expect(decomposeCoverage("2025Q1", then_, now)).toBeNull();
  });

  it("is null when a needed cell is missing — never a guessed zero", () => {
    const then_ = [bucket("III", 10, 0.2), { group: "IV", gross: 10, provision: null, share: null, coverage: null }, bucket("V", 80, 0.9)];
    const now = [bucket("III", 20, 0.2), bucket("IV", 20, 0.2), bucket("V", 60, 0.7)];
    expect(decomposeCoverage("2025Q1", then_, now)).toBeNull();
  });
});

describe("label folding + line search", () => {
  it("matches Turkish, English and fused core-margin labels", () => {
    const lines = [
      { period: "2026Q1", hierarchy: "III.", item_name: "NET FAİZ GELİRİ", amount: 100 },
      { period: "2025Q1", hierarchy: "III.", item_name: "NETPROFIT SHARE INCOME", amount: 90 },
    ];
    const re = /NET\s*(FAIZ|KAR\s*PAYI|INTEREST|PROFIT\s*SHARE)/;
    expect(findPlLine(lines, "2026Q1", re)?.amount).toBe(100);
    expect(findPlLine(lines, "2025Q1", re)?.amount).toBe(90);
    expect(findPlLine(lines, "2024Q1", re)).toBeNull();
  });

  it("folds dotted/dotless i both directions", () => {
    expect(foldTr("faİz")).toBe("FAIZ");
    expect(foldTr("KARŞILIK")).toContain("KAR");
  });
});

describe("trailingAverage — the 5-point convention", () => {
  it("averages available points and honours the 2-point minimum", () => {
    const m = new Map([
      ["2026Q1", 100],
      ["2025Q4", 90],
      ["2025Q2", 80], // 2025Q3 missing — averages the present ones
    ]);
    expect(trailingAverage(m, "2026Q1")).toBeCloseTo(90, 5);
    expect(trailingAverage(new Map([["2026Q1", 100]]), "2026Q1")).toBeNull();
  });
});

describe("licence classes", () => {
  it("collapses ownership codes into licence classes", () => {
    expect(licenceClassOf("GARAN")).toBe("deposit");
    expect(licenceClassOf("ZIRAAT")).toBe("deposit");
    expect(licenceClassOf("ALBRK")).toBe("participation");
    expect(licenceClassOf("TSKB")).toBe("devinv");
  });
});

describe("comparator", () => {
  const emptyBundle = (): SeriesBundle => ({
    bsTotal: new Map(),
    bsFc: new Map(),
    plByRole: new Map(),
    plLines: [],
    equityClosing: new Map(),
    stages: new Map(),
    capital: new Map(),
    liquidity: new Map(),
    freeProvision: new Map(),
    deposits: new Map(),
  });

  it("de-cumulates YTD net income and reports directions", () => {
    const b = emptyBundle();
    b.plByRole.set(
      "period_net",
      new Map([
        [ordFor("2025Q4"), 4000],
        [ordFor("2025Q3"), 2500],
        [ordFor("2026Q1"), 1500],
      ]),
    );
    b.bsTotal.set("2026Q1", 1000).set("2025Q4", 900).set("2025Q1", 600);
    const out = buildComparatives(b, "2026Q1");
    const q = out.find((c) => c.metric === "net_income_quarterly")!;
    expect(q.now).toBe(1500); // Q1 YTD is one quarter
    expect(q.qoq.prior).toBe(1500); // 2025Q4 single = 4000 − 2500
    expect(q.qoq.direction).toBe("flat");
    const assets = out.find((c) => c.metric === "total_assets")!;
    expect(assets.qoq.delta).toBe(100);
    expect(assets.yoy.delta).toBe(400);
    expect(assets.yoy.direction).toBe("up");
  });

  it("null priors never fabricate a zero", () => {
    const b = emptyBundle();
    b.bsTotal.set("2026Q1", 1000);
    const assets = buildComparatives(b, "2026Q1").find((c) => c.metric === "total_assets")!;
    expect(assets.qoq.prior).toBeNull();
    expect(assets.qoq.delta).toBeNull();
    expect(assets.qoq.direction).toBeNull();
  });

  function ordFor(p: string): number {
    return Number(p.slice(0, 4)) * 4 + Number(p.slice(5)) - 1;
  }
});

describe("guardMemo — structural abstention", () => {
  const dataBlock = [
    "npl_ratio_pct: 1.33",
    "stage3_coverage_pct: 48.3",
    "net_income_ttm: 2205403",
    "car_pct: 22.13",
  ].join("\n");

  const shaped = (middle: string) =>
    `# Coverage collapsed to 48.3%\n\n## First-read scorecard\n\n| metric | value |\n| NPL | 1.33 |\n\n` +
    `## What changed\n\n${middle}\n\n` +
    "## Asset quality\n\nCoverage sits at 48.3%.\n\n" +
    "## Capital\n\nCAR is 22.13%.\n\n" +
    "## What the auditor said\n\nClean review, limited assurance.\n\n" +
    "## What to watch\n\n- Coverage stabilising.\n\n" +
    "## Bottom line\n\nThe fall is structural.";

  it("passes a memo whose figures are all in the data (incl. % forms)", async () => {
    const { guardMemo } = await import("./guard");
    const g = guardMemo(
      shaped(
        "The NPL ratio of 1.33% conceals it. TTM net income was 2,205,403 thousand TL against a CAR of 22.13%.",
      ),
      dataBlock,
    );
    expect(g.passed).toBe(true);
    expect(g.structure_ok).toBe(true);
    expect(g.dropped).toHaveLength(0);
  });

  it("drops the paragraph carrying an invented figure, keeps the rest", async () => {
    const { guardMemo } = await import("./guard");
    const g = guardMemo(shaped("NPL sits at 5.2% which flatters.\n\nCAR is 22.13%."), dataBlock);
    expect(g.passed).toBe(false);
    expect(g.dropped).toHaveLength(1);
    expect(g.dropped[0].unsupported).toContain(5.2);
    expect(g.body).toContain("22.13");
    expect(g.body).not.toContain("5.2%");
  });

  it("never edits a figure — the paragraph goes, verbatim", async () => {
    const { guardMemo } = await import("./guard");
    const bad = "Profit was 9,999,999 thousand TL.";
    const g = guardMemo(shaped(bad), dataBlock);
    expect(g.body).not.toContain("9,999,999");
    expect(g.dropped[0].paragraph).toBe(bad);
  });

  it("catches denomination-scaled inventions the amount floor missed", async () => {
    // The ₺700m hole from calibration round 2: amounts are thousand TL, so a
    // figure written in millions is numerically < 1000 and floor-exempt.
    const { unsupportedDenominatedFigures } = await import("./guard");
    const data = [7_000_000, 2_205_403]; // ₺7.0bn and ₺2.2bn in thousand TL
    expect(unsupportedDenominatedFigures("overstated by ₺700 million", data)).toEqual([700]);
    expect(unsupportedDenominatedFigures("a release of ₺7.0bn", data)).toEqual([]);
    expect(unsupportedDenominatedFigures("income of ₺2.2 bn (2,205,403 thousand TL)", data)).toEqual([]);
  });

  it("does not part-match a grouped figure before a denomination word", async () => {
    // AKBNK run: "49,730,674 million TL" (in the data) part-matched as
    // "730,674 million" and flagged a phantom. Number boundary required.
    const { unsupportedDenominatedFigures } = await import("./guard");
    const data = [49_730_674];
    expect(unsupportedDenominatedFigures("sector assets of 49,730,674 million TL", data)).toEqual([]);
    expect(unsupportedDenominatedFigures("sektör aktifleri 49.730.674 milyon TL", data)).toEqual([]);
  });

  it("drops a wrong direction word between two right numbers", async () => {
    // The residual class: "CAR 16.12% above the sector median of 16.52%".
    const { contradictedComparisons } = await import("./guard");
    expect(contradictedComparisons("CAR 16.12% is above the sector median of 16.52%")).toHaveLength(1);
    expect(contradictedComparisons("CAR 16.12% is below the sector median of 16.52%")).toHaveLength(0);
    // Delta forms and multi-number sentences are out of scope — stand down.
    expect(contradictedComparisons("up 0.14 pp and above the 2.47% median")).toHaveLength(0);
    expect(contradictedComparisons("CAR 16.12% above both 16.52% and 15.33%")).toHaveLength(0);
    expect(contradictedComparisons("not above the 16.52% level from 16.12%")).toHaveLength(0);
  });

  it("data hash ignores macro but tracks bank data", async () => {
    const { computeDataHash } = await import("./runner");
    const { buildAnalystSections } = await import("./sections");
    const emptyDb: Queryable = {
      all: async (sql: string) => {
        if (/analyst_/.test(sql)) throw new Error("no such table");
        return [];
      },
    };
    const mkInput = async () => ({
      sections: await buildAnalystSections(emptyDb, "GARAN", "2026Q1", "unconsolidated"),
      peers: {
        licence_class: "deposit", peer_count: 0, rows: [],
        medians: { car: null, cet1: null, car_minus_cet1_pp: null, npl_ratio_pct: null,
          stage2_ratio_pct: null, stage3_coverage_pct: null, ldr_pct: null, roe_ttm_pct: null },
      },
      comparatives: [] as import("./comparator").MetricChange[],
    });
    const a = await mkInput();
    const b = await mkInput();
    b.sections.macro.usd_try = 99.9; // daily market noise
    const c = await mkInput();
    c.sections.earnings.net_income_ttm = 123456789; // a filing changed
    expect(computeDataHash(a)).toBe(computeDataHash(b));
    expect(computeDataHash(a)).not.toBe(computeDataHash(c));
  });

  it("drops a paragraph carrying a template placeholder", async () => {
    // The ranked-gates run left "(e.g., TL X thousand)" in a watch bullet —
    // scaffolding from a model that could not find a threshold.
    const { guardMemo } = await import("./guard");
    const g = guardMemo(shaped("Monitor releases (e.g., TL X thousand) next quarter."), dataBlock);
    expect(g.passed).toBe(false);
    expect(g.body).not.toContain("TL X");
  });

  it("strips preamble before the headline instead of judging it", async () => {
    // DeepSeek's retry prepended an apology carrying the offending figures.
    const { guardMemo } = await import("./guard");
    const g = guardMemo(
      "I apologize — I previously used 9,999,999 which is wrong.\n\n" +
        shaped("The NPL ratio of 1.33% is the fact."),
      dataBlock,
    );
    expect(g.passed).toBe(true);
    expect(g.body).not.toContain("apologize");
  });

  it("fails a leaked reasoning monologue even when its figures all match", async () => {
    // The 2026-08-04 calibration failure: nemotron wrote its planning into the
    // content channel. Every echoed number was in the data, so the figure
    // check passed it — form is a claim too.
    const { guardMemo } = await import("./guard");
    const leak =
      "We need to write a credit analyst memo. We must not compute new numbers. " +
      "We can quote car_pct: 22.13 and npl_ratio_pct: 1.33 as given.";
    const g = guardMemo(leak, dataBlock);
    expect(g.structure_ok).toBe(false);
    expect(g.passed).toBe(false);
  });
});

describe("storyGates — the deterministic editorial layer", () => {
  const baseInput = async (overrides: {
    signals?: { signal_id: string; signal_type: string; severity: string; payload: string }[];
    roeReal?: number;
    noncore?: number | null;
    gap?: number | null;
    npl?: number | null;
  }) => {
    const { buildAnalystSections } = await import("./sections");
    const emptyDb: Queryable = {
      all: async (sql: string) => {
        if (/analyst_/.test(sql)) throw new Error("no such table");
        return [];
      },
    };
    const sections = await buildAnalystSections(emptyDb, "GARAN", "2026Q1", "unconsolidated");
    sections.comparability.signals_this_period = overrides.signals ?? [];
    sections.earnings.roe_real_pct = overrides.roeReal ?? null;
    sections.earnings.roe_ttm_pct = 29.32;
    sections.macro.cpi_yoy_pct = 30.87;
    sections.capital.noncore_share_of_car = overrides.noncore ?? 0.249;
    sections.capital.car_minus_cet1_pp = overrides.gap ?? 4.68;
    sections.asset_quality.npl_ratio_pct = overrides.npl ?? null;
    return {
      sections,
      peers: {
        licence_class: "deposit",
        peer_count: 20,
        medians: {
          car: 15.6, cet1: 11.71, car_minus_cet1_pp: 4.64, npl_ratio_pct: 2.67,
          stage2_ratio_pct: 9.87, stage3_coverage_pct: 63.35, ldr_pct: 85.54, roe_ttm_pct: 25.74,
        },
        rows: [],
      },
      comparatives: [] as import("./comparator").MetricChange[],
    };
  };

  it("declares GARAN's capital story DEAD and its real-terms story LIVE", async () => {
    const { storyGates } = await import("./prompt");
    const gates = storyGates(await baseInput({ roeReal: -1.18, npl: 3.69 }));
    const by = Object.fromEntries(gates.map((g) => [g.story, g]));
    expect(by.capital_composition.live).toBe(false);
    expect(by.capital_composition.reason).toContain("do NOT manufacture");
    expect(by.real_terms.live).toBe(true);
    expect(by.real_terms.reason).toContain("SHRINKING");
    expect(by.peer_deviation.live).toBe(true); // NPL 3.69 vs median 2.67
    expect(by.free_provision.live).toBe(false);
  });

  it("declares SKBNK's stories LIVE off the detector signals, ranked", async () => {
    const { storyGates } = await import("./prompt");
    const gates = storyGates(
      await baseInput({
        signals: [
          { signal_id: "a", signal_type: "divergence", severity: "alert", payload: '{"subtype":"capital_composition"}' },
          { signal_id: "b", signal_type: "divergence", severity: "alert", payload: '{"subtype":"npl_coverage"}' },
        ],
        noncore: 0.61,
        gap: 13.49,
        roeReal: -10.05,
      }),
    );
    const by = Object.fromEntries(gates.map((g) => [g.story, g]));
    expect(by.capital_composition.live).toBe(true);
    expect(by.npl_coverage_divergence.live).toBe(true);
    expect(by.real_terms.live).toBe(true);
    // Live stories come first, in editorial precedence — capital leads here.
    expect(gates[0].story).toBe("capital_composition");
    expect(gates[0].live).toBe(true);
  });

  it("ranks the FP re-base above regime-wide real-terms for an ALBRK-shaped bank", async () => {
    const { storyGates } = await import("./prompt");
    const input = await baseInput({ roeReal: -1.99, noncore: 0.47, gap: 7.41 });
    input.sections.governance.is_free_provision_qualified = true;
    const gates = storyGates(input);
    const live = gates.filter((g) => g.live).map((g) => g.story);
    expect(live[0]).toBe("free_provision"); // the LEAD — not real_terms
    expect(live).toContain("real_terms");
    expect(live).toContain("capital_composition");
  });

  it("coverage gate holds via the data fallback when signals are absent", async () => {
    // Pre-freeze-lift D1 has no analyst_signals — the SKBNK-class divergence
    // must still gate LIVE from the decomposition + comparatives alone.
    const { storyGates } = await import("./prompt");
    const input = await baseInput({ roeReal: -10.05 });
    input.sections.asset_quality.coverage_decomposition = {
      window_start: "2025Q1", coverage_then_pct: 67.26, coverage_now_pct: 48.32,
      total_fall_pp: 18.94, counterfactual_now_balances_then_rates_pct: 55.13,
      mix_pp: 12.13, erosion_pp: 6.81,
    };
    input.comparatives = [{
      metric: "npl_ratio_pct", unit: "pp", now: 1.33,
      qoq: { prior: 1.29, delta: 0.04, growth_pct: null, direction: "flat" },
      yoy: { prior: 1.45, delta: -0.12, growth_pct: null, direction: "down" },
    }];
    const by = Object.fromEntries(storyGates(input).map((g) => [g.story, g]));
    expect(by.npl_coverage_divergence.live).toBe(true);
    expect(by.npl_coverage_divergence.reason).toContain("12.13pp mix");
  });

  it("words the coverage decomposition by sign (GARAN 2026Q1: negative mix offset the fall)", async () => {
    const { coverageDecompositionLines } = await import("./prompt");
    const garan = coverageDecompositionLines({
      window_start: "2025Q1", coverage_then_pct: 65.7, coverage_now_pct: 62.76,
      total_fall_pp: 2.94, counterfactual_now_balances_then_rates_pct: 67.27,
      mix_pp: -1.58, erosion_pp: 4.51,
    }).join(" ");
    expect(garan).toContain("fell 2.94pp");
    expect(garan).toContain("MIX RAISED coverage by 1.58pp");
    expect(garan).toContain("did not cause it");
    expect(garan).toContain("lowered coverage by 4.51pp");
    expect(garan).not.toContain("lightly-provisioned");
    const skbnk = coverageDecompositionLines({
      window_start: "2025Q1", coverage_then_pct: 67.26, coverage_now_pct: 48.32,
      total_fall_pp: 18.94, counterfactual_now_balances_then_rates_pct: 55.13,
      mix_pp: 12.13, erosion_pp: 6.81,
    }).join(" ");
    expect(skbnk).toContain("MIX lowered coverage by 12.13pp");
    const rose = coverageDecompositionLines({
      window_start: "2025Q1", coverage_then_pct: 60, coverage_now_pct: 63,
      total_fall_pp: -3, counterfactual_now_balances_then_rates_pct: 61,
      mix_pp: -1, erosion_pp: -2,
    }).join(" ");
    expect(rose).toContain("rose 3pp");
    expect(rose).toContain("within-group coverage rates RAISED coverage by 2pp");
  });

  it("renders discontinued-ops signals as an exit, never as new business", async () => {
    const { signalSentence } = await import("./prompt");
    const s = signalSentence({
      signal_type: "perimeter_change",
      payload: JSON.stringify({ subtype: "discontinued_ops", direction: "appeared", current_amount: 399875, prior_amount: null }),
    });
    expect(s).toContain("EXITING");
    expect(s).toContain("NOT adding");
  });

  it("flags comparability events from non-divergence signals", async () => {
    const { storyGates } = await import("./prompt");
    const gates = storyGates(
      await baseInput({
        signals: [{ signal_id: "c", signal_type: "cross_period_mismatch", severity: "alert", payload: "{}" }],
      }),
    );
    const by = Object.fromEntries(gates.map((g) => [g.story, g]));
    expect(by.comparability_events.live).toBe(true);
  });
});

describe("prompt rendering", () => {
  it("carries every NPL amount and source page from the database into analyst evidence", async () => {
    const { renderDataBlock } = await import("./prompt");
    const { buildAnalystSections } = await import("./sections");
    const db: Queryable = { all: async <T>(sql: string): Promise<T[]> => {
      if (!sql.includes("FROM bank_audit_npl_movement")) return [];
      for (const field of ["fx_diff", "accrual_movement", "other_movement", "provision", "net_balance", "source_page"]) {
        expect(sql).toContain(field);
      }
      return ["III", "IV", "V"].map(group_code => ({
        period: "2022Q4", group_code, opening_balance: 1_000_000, additions: 50_000,
        transfers_in: 0, transfers_out: 0, collections: 10_000, write_offs: 20_000,
        sold: 30_000, fx_diff: group_code === "IV" ? null : 10_000,
        accrual_movement: null, other_movement: group_code === "V" ? -254_928 : 0,
        closing_balance: 745_072, provision: 500_000, net_balance: 245_072, source_page: 135,
      })) as T[];
    } };
    const sections = await buildAnalystSections(db, "GARAN", "2022Q4", "consolidated");
    expect(sections.asset_quality.npl_movement[2]).toMatchObject({
      fx_diff_ytd: 10_000, accrual_movement_ytd: null, other_movement_ytd: -254_928,
      provision: 500_000, net_balance: 245_072, source_page: 135,
    });
    const input = { sections, peers: { licence_class: "deposit", peer_count: 0,
      medians: { car: null, cet1: null, car_minus_cet1_pp: null, npl_ratio_pct: null,
        stage2_ratio_pct: null, stage3_coverage_pct: null, ldr_pct: null, roe_ttm_pct: null }, rows: [] },
      comparatives: [] };
    const block = renderDataBlock(input);
    const npl = block.slice(block.indexOf("## NPL movement"));
    const fields = (label: string) => npl.split("\n").find(l => l.startsWith(`  ${label} |`))!.split(" | ");
    expect(fields("V").slice(8)).toEqual(["10000", "n/a", "-254928", "745072", "500000", "245072", "135"]);
    expect(fields("TOTAL")[8]).toBe("n/a"); // one group's FX is missing
    expect(fields("TOTAL")[9]).toBe("n/a"); // accrual was not disclosed
    expect(fields("TOTAL")[10]).toBe("-254928");
    sections.asset_quality.npl_movement.pop();
    const incomplete = renderDataBlock(input).split("\n").find(l => l.startsWith("  TOTAL |"))!;
    expect(incomplete.split(" | ").slice(1, -1).every(v => v === "n/a")).toBe(true);
  });

  it("prints gaps as NOT AVAILABLE and signals with severity", async () => {
    const { renderDataBlock } = await import("./prompt");
    const { buildAnalystSections } = await import("./sections");
    const emptyDb: Queryable = {
      all: async (sql: string) => {
        if (/analyst_/.test(sql)) throw new Error("no such table");
        return [];
      },
    };
    const sections = await buildAnalystSections(emptyDb, "SKBNK", "2026Q1", "unconsolidated");
    const block = renderDataBlock({
      sections,
      peers: {
        licence_class: "deposit",
        peer_count: 0,
        medians: {
          car: null, cet1: null, car_minus_cet1_pp: null, npl_ratio_pct: null,
          stage2_ratio_pct: null, stage3_coverage_pct: null, ldr_pct: null, roe_ttm_pct: null,
        },
        rows: [],
      },
      comparatives: [],
    });
    expect(block).toContain("NOT AVAILABLE");
    expect(block).toContain("reporting_unit: bin");
    expect(block).toContain("never zero");
  });
});

describe("buildAnalystSections — resilience on an empty database", () => {
  const emptyDb: Queryable = {
    all: async (sql: string) => {
      if (/analyst_basis_metadata|analyst_signals/.test(sql)) {
        throw new Error("no such table"); // the pre-freeze-lift D1 state
      }
      return [];
    },
  };

  it("resolves with nulls + gaps, and the sweep-horizon unit fallback", async () => {
    const s = await buildAnalystSections(emptyDb, "GARAN", "2026Q1", "unconsolidated");
    expect(s.meta.bank_ticker).toBe("GARAN");
    expect(s.earnings.net_income_ttm).toBeNull();
    expect(s.asset_quality.coverage_decomposition).toBeNull();
    expect(s.comparability.reporting_unit).toBe("bin"); // ≤ sweep horizon
    expect(s.comparability.unit_source).toBe("sweep-2026-08-01");
    expect(s.comparability._gaps.length).toBeGreaterThan(0);
    expect(s.securities.breakdown_available).toBe(false);
  });

  it("never silently assumes thousands past the sweep horizon", async () => {
    const s = await buildAnalystSections(emptyDb, "GARAN", "2026Q2", "unconsolidated");
    expect(s.comparability.reporting_unit).toBeNull();
    expect(s.comparability.unit_source).toBe("pending_regex");
  });
});
