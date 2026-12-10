import { describe, expect, it } from "vitest";
import { createText } from "@/i18n/text";
import {
  assetQualityChapter,
  balanceSheetChapter,
  banksChapter,
  capitalChapter,
  capitalStep,
  creditChapter,
  groupsChapter,
  networkChapter,
  openingClaims,
  profitabilityChapter,
  shiftMonth,
  yearAgo,
} from "./front-page";

const en = createText("en");
const tr = createText("tr");

/** Monthly points from 2023-09, one per value. */
function monthly(values: (number | null)[], start = "2023-09") {
  return values.map((value, i) => ({ period: shiftMonth(start, i), value }));
}

/** Weekly points from 2025-11-21, seven days apart. */
function weekly(values: number[]) {
  const t0 = Date.UTC(2025, 10, 21);
  return values.map((value, i) => ({ period: new Date(t0 + i * 7 * 86_400_000).toISOString().slice(0, 10), value }));
}

const ramp = (from: number, to: number, n: number) => Array.from({ length: n }, (_, i) => from + ((to - from) * i) / (n - 1));

describe("period helpers", () => {
  it("matches a year ago by period, not by offset", () => {
    const s = monthly(ramp(1, 2, 13));
    expect(yearAgo(s)).toEqual({ period: "2023-09", value: 1 });
    // A missing month in between must not shift the comparison.
    const holed = s.filter((_, i) => i !== 5);
    expect(yearAgo(holed)?.period).toBe("2023-09");
    // No observation exactly twelve months back → null, never a neighbour.
    expect(yearAgo(s.slice(1))).toBeNull();
  });
});

describe("openingClaims", () => {
  it("states growth and a rising NPL run", () => {
    const claims = openingClaims({ loansYoY: weekly([30, 32, 34.1]), npl: monthly(ramp(2, 3, 13)) }, en);
    expect(claims).toEqual([
      "Nominal lending is up 34% in a year.",
      "The share of loans going bad has risen for 12 months straight.",
    ]);
  });

  it("flips both claims when the data flips", () => {
    const claims = openingClaims({ loansYoY: weekly([-1, -2, -4.2]), npl: monthly(ramp(3, 2, 6)) }, en);
    expect(claims[0]).toBe("Nominal lending is down 4.2% in a year.");
    expect(claims[1]).toBe("The share of loans going bad has fallen for 5 months straight.");
  });

  it("falls back to a level when there is no run, and to nothing without data", () => {
    const claims = openingClaims({ loansYoY: [], npl: monthly([2, 2.1, 2.0]) }, en);
    expect(claims).toEqual(["The share of loans going bad is 2.00%."]);
    expect(openingClaims({ loansYoY: [], npl: [] }, en)).toEqual([]);
  });
});

describe("creditChapter", () => {
  const groups = [
    { label: "State", value: 37 },
    { label: "Domestic", value: 28.4 },
    { label: "Participation", value: 38.9 },
    { label: "Foreign", value: null },
  ];

  it("names a slowdown from the peak, and marks both operands", () => {
    const yoy = weekly([...ramp(40, 44.4, 10), ...ramp(44, 34.1, 42)]);
    const c = creditChapter({ yoy, groups, realFx: -2.5 }, en);
    expect(c.topic).toBe(false);
    expect(c.title).toMatch(/^Annual loan growth has slowed from 44% to 34% since /);
    expect(c.marks?.map((m) => m.label)).toEqual(["44.4%", "34.1%"]);
    expect(c.lede.join(" ")).toContain("participation banks are growing fastest, at 38.9%, and domestic private banks slowest, at 28.4%");
    expect(c.lede.join(" ")).toContain("shrank 2.5%");
  });

  it("names a pickup when the series is inverted", () => {
    const yoy = weekly([...ramp(30, 25, 10), ...ramp(25.5, 33, 42)]);
    const c = creditChapter({ yoy, groups: [], realFx: 1.2 }, en);
    expect(c.title).toMatch(/^Annual loan growth has picked up from 25% to 33% since /);
    expect(c.title).not.toMatch(/slowed/);
    expect(c.lede.join(" ")).toContain("grew 1.2%");
  });

  it("states the range when growth has not turned, and the topic without data", () => {
    const c = creditChapter({ yoy: weekly(ramp(30, 31, 52)), groups: [] }, en);
    expect(c.title).toBe("Annual loan growth has stayed between 30% and 31% for a year");
    expect(creditChapter({ yoy: [], groups }, en)).toEqual({ title: "Credit", topic: true, lede: [] });
  });
});

describe("assetQualityChapter", () => {
  const labels = { "10001": "Sector", "10006": "State", "10003": "Participation" };
  const rows = (sector: number[], state: number[], part: number[]) => [
    ...monthly(sector).map((p) => ({ ...p, bank_type_code: "10001" })),
    ...monthly(state).map((p) => ({ ...p, bank_type_code: "10006" })),
    ...monthly(part).map((p) => ({ ...p, bank_type_code: "10003" })),
  ];

  it("says every group is higher only when every group is", () => {
    const c = assetQualityChapter({ rows: rows(ramp(2.29, 3.05, 13), ramp(1.8, 2.5, 13), ramp(1.86, 2.97, 13)), labels, stage2: 9.1 }, en);
    expect(c.title).toBe("Every bank group's NPL ratio is higher than a year ago");
    expect(c.lede[0]).toMatch(/^The sector ratio rose from 2\.29% to 3\.05% between .+, increasing in each of those twelve months\.$/);
    expect(c.lede[1]).toBe("Of the groups, participation banks moved most, up 1.11 points to 2.97%.");
    expect(c.lede[2]).toContain("9.10% of loans sit in Stage 2");
  });

  it("flips to lower, and counts a mixed year", () => {
    const down = assetQualityChapter({ rows: rows(ramp(3, 2, 13), ramp(3, 2, 13), ramp(3, 2.5, 13)), labels }, en);
    expect(down.title).toBe("Every bank group's NPL ratio is lower than a year ago");
    expect(down.lede[0]).toContain("fell from 3.00% to 2.00%");
    const mixed = assetQualityChapter({ rows: rows(ramp(2, 2.2, 13), ramp(2, 2.4, 13), ramp(2, 1.8, 13)), labels }, en);
    expect(mixed.title).toBe("1 of 2 bank groups have a higher NPL ratio than a year ago");
  });

  it("returns the topic when no group has a year of history", () => {
    expect(assetQualityChapter({ rows: rows([2], [2], [2]), labels }, en).topic).toBe(true);
  });
});

describe("capitalChapter", () => {
  const car = monthly([...ramp(18.5, 19.69, 16), 16.77, 16.8, 16.52, 16.37, 16.34, 16.59, 16.61, 16.6, 16.7]);

  it("finds the step and the level it settled at", () => {
    const step = capitalStep(car);
    expect(step?.delta).toBeCloseTo(-2.92, 2);
    const c = capitalChapter({ car }, en);
    expect(c.title).toMatch(/^Capital adequacy dropped 2\.92 points in .+ and has held near 16\.6% since$/);
    expect(c.lede[0]).toMatch(/stayed between 16\.34% and 16\.80% in every month since/);
    expect(c.lede[1]).toBe("It is 4.70 points above BDDK's 12% target ratio.");
    expect(c.marks?.[0].label).toBe("−2.92 pts");
  });

  it("calls an upward step a jump", () => {
    const up = car.map((p) => ({ ...p, value: 40 - (p.value as number) }));
    expect(capitalChapter({ car: up }, en).title).toMatch(/^Capital adequacy jumped 2\.92 points/);
  });

  it("without a step, compares with a year ago — and never claims a buffer that isn't there", () => {
    const drift = monthly(ramp(17, 15.5, 25));
    expect(capitalChapter({ car: drift }, en).title).toBe("Capital adequacy is 0.75 points lower than a year ago, at 15.50%");
    const thin = monthly(ramp(11.6, 11.7, 25));
    const c = capitalChapter({ car: thin }, en);
    expect(c.title).toBe("Capital adequacy stands at 11.70%, 0.30 points below the 12% target");
    expect(c.lede[1]).toBe("It is 0.30 points below BDDK's 12% target ratio.");
  });
});

describe("profitabilityChapter", () => {
  it("combines the margin and return directions into one heading", () => {
    const roe = monthly(ramp(30.35, 25.49, 13));
    const nim = monthly(ramp(3.93, 4.98, 13));
    const c = profitabilityChapter({ roe, nim, cpiAvg: 33.1, realRoe: -5.6, funding: 39.5 }, en);
    expect(c.title).toBe("Over the year, the margin widened and returns fell");
    expect(c.lede).toEqual([
      "Annualised return on equity was 25.49% in Sep 2024, down from 30.35% a year earlier.",
      "The net interest margin rose to 4.98% from 3.93% over the same months.",
      "Deflated by 12-month average inflation of 33.1%, the return on equity is −5.6% in real terms.",
      "The TCMB's weighted average funding cost is 39.50%.",
    ]);
    const flipped = profitabilityChapter({ roe: monthly(ramp(25, 30, 13)), nim: monthly(ramp(5, 4, 13)) }, en);
    expect(flipped.title).toBe("Over the year, the margin narrowed and returns rose");
    const flat = profitabilityChapter({ roe: monthly(ramp(25, 25.5, 13)), nim: monthly(ramp(4, 4.1, 13)) }, en);
    expect(flat.title).toBe("Over the year, the margin and returns both held steady");
  });
});

describe("balance sheet, banks, groups and network", () => {
  const part = (id: string, amount: number | null) => ({ id, label: id, values: { amount } });

  it("reads loan and deposit shares, and refuses a side with a missing part", () => {
    const d = {
      period: "2026-09", total: 100e6,
      assets: [part("loans", 55e6), part("securities", 25e6), part("other", 20e6)],
      funding: [part("deposits", 60e6), part("equity", 10e6), part("other", 30e6)],
      loansYoY: 30.2, depositsYoY: 28.1,
    };
    const c = balanceSheetChapter(d, en);
    expect(c.title).toBe("Loans make up 55% of the sector's assets, and deposits fund 60%");
    expect(c.lede[0]).toBe("The sector's total assets were ₺100.00 trn in Sep 2026.");
    expect(balanceSheetChapter({ ...d, assets: [part("loans", null), part("other", 1)] }, en).topic).toBe(true);
  });

  it("measures concentration over the banks it was given", () => {
    const rows = [
      { ticker: "A", name: "Alpha", assets: 40, assetsAgo: 30, car: 14.5 },
      { ticker: "B", name: "Beta", assets: 30, assetsAgo: null, car: 18.5 },
      { ticker: "C", name: "Gamma", assets: 20, assetsAgo: 18, car: null },
      { ticker: "D", name: "Delta", assets: 10, assetsAgo: 9, car: 13.6 },
    ];
    const c = banksChapter({ rows, quarter: "Q3 2026" }, en);
    expect(c.title).toBe("Alpha alone holds 40.0% of the assets that banks reported");
    expect(c.lede[1]).toBe("The four largest, Alpha, Beta, Gamma and Delta, account for 100% of it.");
    expect(c.lede[2]).toBe("Capital adequacy ranges from 13.60% at Delta to 18.50% at Beta.");
    expect(banksChapter({ rows: rows.slice(0, 2), quarter: "Q3 2026" }, en).topic).toBe(true);
  });

  it("names the group with the highest return", () => {
    const c = groupsChapter({ roe: [{ label: "State", value: 20 }, { label: "Participation", value: 31.2 }, { label: "Foreign", value: null }], period: "2026-09" }, en);
    expect(c.title).toBe("Among bank groups, participation banks earn the highest return on equity, at 31.2%");
    expect(c.lede[0]).toMatch(/^Returns are lowest among state banks, at 20\.0%\./);
  });

  it("signs the network changes from the data", () => {
    const c = networkChapter({ branches: monthly([10000, 9500]), atms: monthly([20000, 21000]), staff: monthly([200000, 200000]) }, en);
    expect(c.lede[1]).toBe("Since Sep 2023, the branch count has changed by −5.0%, ATMs by +5.0% and staff by +0.0%.");
  });
});

describe("Turkish", () => {
  it("translates every branch it renders, keeping the figures", () => {
    const claims = openingClaims({ loansYoY: weekly([34.1]), npl: monthly(ramp(2, 3, 13)) }, tr);
    expect(claims).toEqual(["Nominal krediler bir yılda %34 arttı.", "Sorunlu kredilerin payı 12 aydır aralıksız artıyor."]);
    const c = creditChapter({ yoy: weekly([...ramp(40, 44.4, 10), ...ramp(44, 34.1, 42)]), groups: [{ label: "State", value: 37 }, { label: "Domestic", value: 28.4 }] }, tr);
    expect(c.title).toMatch(/^Yıllık kredi büyümesi, .+ zirvesindeki %44 seviyesinden %34 seviyesine yavaşladı$/);
    expect(c.lede[1]).toBe("Banka grupları arasında en hızlı %37.0 ile kamu bankaları, en yavaş %28.4 ile yerli özel bankalar büyüyor.");
    const p = profitabilityChapter({ roe: monthly(ramp(30, 25, 13)), nim: monthly(ramp(4, 5, 13)) }, tr);
    expect(p.title).toBe("Son bir yılda marj genişledi, kârlılık düştü");
  });
});
