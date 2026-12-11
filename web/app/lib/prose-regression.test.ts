/**
 * The regime-flip gate.
 *
 * A 2026-07 audit found 41 sentences on the dashboard that asserted a direction
 * and never checked it. The worst of them did not merely go stale — they said the
 * OPPOSITE of the chart beneath them the moment the data turned: "rising, but
 * slowly" beside a falling NPL; "The NPL stock is growing −8.0% y/y".
 *
 * Fixing the 41 is not the same as stopping the 42nd. So: feed every insight
 * builder a fixture in which EVERY series rises, and assert that not one falling
 * word comes out. Then invert it.
 *
 * The test is decisive because it reads the OUTPUT TEXT, not the code path — it
 * does not care whether a word arrived from `direction()` or was typed into a
 * template literal. A directional word that does not move with its data fails
 * here, however it got there.
 *
 * It passes now. It FAILED on the code as it stood before this lane
 * (insights.ts's "— rising, but slowly" survives a falling NPL), which is the
 * evidence that it is a gate and not ceremony.
 */
import { describe, expect, it } from "vitest";
import { DOWN_WORDS, UP_WORDS } from "./prose";
import {
  assetQualityInsights,
  bopInsights,
  budgetInsights,
  capitalInsights,
  creditInsights,
  depositsInsights,
  economyInsights,
  growthInsights,
  inflationInsights,
  liquidityInsights,
  marketRiskInsights,
  overviewInsights,
  profitabilityInsights,
  tradeInsights,
  type SeriesPoint,
  type TabTakeaway,
} from "./insights";

// Directional words the sentences use that are NOT in the closed VERBS vocabulary
// (they come from guarded ternaries). Included on purpose: a guarded word passes,
// an unguarded one fails, and that is exactly the distinction under test.
//
// Every word here must describe the direction of a SERIES. Words about a derived
// gap or spread are out of scope: a uniform ramp leaves every difference at zero,
// so the fixture cannot give them a direction to contradict. (This is why
// "easing" had to stop meaning "the funding gap narrows" in insights.ts — one
// word cannot mean a falling rate in one sentence and a closing gap in another
// and still be checkable.)
const EXTRA_UP = ["creeping up", "accelerating", "gaining", "widening", "deteriorating"];
const EXTRA_DOWN = ["easing", "cooling", "losing", "compressing", "slipping", "receding"];

const UP = [...UP_WORDS, ...EXTRA_UP];
const DOWN = [...DOWN_WORDS, ...EXTRA_DOWN];

/** 24 monthly points, monotone. `sign` = +1 rising, −1 falling. */
function ramp(sign: 1 | -1, { start = 20, step = 0.6 } = {}): SeriesPoint[] {
  return Array.from({ length: 24 }, (_, i) => {
    const m = (i % 12) + 1;
    const y = 2024 + Math.floor(i / 12);
    return {
      period: `${y}-${String(m).padStart(2, "0")}`,
      value: start + sign * step * i,
    };
  });
}

const say = (t: TabTakeaway): string =>
  [t.headline, ...t.items.map((i) => i.text)].join(" · ").toLowerCase();

const hits = (text: string, words: readonly string[]): string[] =>
  words.filter((w) => new RegExp(`\\b${w}\\b`).test(text));

/**
 * Every builder, fed the SAME monotone series on every input. Semantics don't
 * matter — the direction does. A rising world must produce no falling word.
 */
function allTabs(sign: 1 | -1): Array<[string, TabTakeaway]> {
  const s = ramp(sign);
  // Start low so a falling ramp stays positive, and vice-versa — we are testing
  // the words, not the null guards.
  const lo = ramp(sign, { start: 40, step: 0.6 });

  return [
    [
      "overview",
      overviewInsights({
        assetsYoY: s, loansYoY: s, depositsYoY: s, npl: s, car: lo, ldr: s, roe: s,
      }),
    ],
    [
      "credit",
      creditInsights({
        yoy: s, mom4: s, yoyState: s, yoyPrivate: s, fxShare: s, cardsYoY: s, smeYoY: s,
      }),
    ],
    [
      "deposits",
      depositsInsights({ yoy: s, loansYoY: s, fxShare: s, demandShare: s, ldr: s }),
    ],
    [
      "assetQuality",
      assetQualityInsights({
        npl: s, coverage: s, grossNpl: s, cardsNpl: s, smeNpl: s, stage2: s,
      }),
    ],
    [
      "capital",
      capitalInsights({ car: lo, cet1: lo, equityYoY: s, leverage: s, assetsYoY: s }),
    ],
    [
      "profitability",
      profitabilityInsights({ roe: s, roa: s, nim: s, opex: s, cpi: s }),
    ],
    [
      "liquidity",
      liquidityInsights({
        tlLdrPublic: s, tlLdrPrivate: s, dollarization: s, netCbrtFunding: s, lcr: lo,
      }),
    ],
    ["marketRisk", marketRiskInsights({ nop: s, gap1y: s })],
    // The macro builders. `importCover`/`ownReserves`/`diffusion` are scalars,
    // not series — the ramp cannot flip them, so they are passed at a fixed value
    // purely to exercise the branches that print them.
    [
      "economy",
      economyInsights({
        cpi: s, exp12m: s, funding: s, realRate: s, gdp: s, unemployment: s,
        caPctGdp: s, usdtry: s, budgetPctGdp: s, importCover: 4.2,
      }),
    ],
    [
      "inflation",
      inflationInsights({
        cpi: s, core: s, ppi: s, cpiMoM: s, exp12m: s, diffusion: 50, diffusionOf: 12,
      }),
    ],
    [
      "growth",
      growthInsights({
        gdp: s, ip: s, consumption: s, investment: s, exports: s, imports: s,
      }),
    ],
    [
      "bop",
      bopInsights({ ca12m: s, core12m: s, neo12m: s, fdi12m: s, portfolio12m: s }),
    ],
    [
      "budget",
      budgetInsights({
        balancePctGdp: lo, primaryPctGdp: lo, taxRealYoY: s, expRealYoY: s, interestShare: s,
      }),
    ],
    [
      "trade",
      tradeInsights({
        balance12m: s, exEnergy12m: s, exports12m: s, imports12m: s, coverage: s, terms: s,
      }),
    ],
  ];
}

describe("regime flip — no sentence may contradict its data", () => {
  it.each(allTabs(1))("%s: says nothing about falling when everything RISES", (_name, t) => {
    expect(hits(say(t), DOWN)).toEqual([]);
  });

  it.each(allTabs(-1))("%s: says nothing about rising when everything FALLS", (_name, t) => {
    expect(hits(say(t), UP)).toEqual([]);
  });

  it("actually produces sentences — a silent builder would pass vacuously", () => {
    for (const [name, t] of allTabs(1)) {
      expect(t.items.length, `${name} produced no items`).toBeGreaterThan(0);
      expect(t.headline.length, `${name} produced no headline`).toBeGreaterThan(10);
    }
  });

  it("has a vocabulary to check — an empty word list would pass vacuously", () => {
    expect(UP.length).toBeGreaterThan(5);
    expect(DOWN.length).toBeGreaterThan(5);
    expect(UP.filter((w) => DOWN.includes(w))).toEqual([]);
  });
});

describe("asset-quality reporting bases", () => {
  it.each(["en", "tr"])("keeps the audited multiplier separate from the published ratio in %s", (locale) => {
    const result = assetQualityInsights({
      npl: [{ period: "2026-06", value: 2.77 }],
      coverage: [], grossNpl: [], cardsNpl: [], smeNpl: [],
      ladder: {
        period: "2026Q2", n: 37,
        stage2Share: 9.5, stage3Share: 5.7, problemShare: 15.2,
        cov2: 9.3, cov3: 35.3, multipleOfPrinted: 15.2 / 5.7,
      },
    }, locale);
    const tr = locale === "tr";
    expect(result.headline).toContain(tr ? "%5,7" : "5.7%");
    expect(result.headline).toContain(tr ? "%15,2" : "15.2%");
    expect(result.headline).toContain(tr ? "2,7" : "2.7");
    expect(result.headline).toContain("37");
    expect(result.headline).not.toContain(tr ? "%2,77" : "2.77%");
    expect(result.items.some((item) => item.text.includes(tr ? "%2,77" : "2.77%"))).toBe(true);
    expect(result.headline).toContain(locale === "tr" ? "2026 2.Ç" : "Q2 2026");
  });
});
