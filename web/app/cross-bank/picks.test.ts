import { describe, expect, it } from "vitest";
import { latestCommonQuarter, parseCompareQuery, writeCompareQuery } from "./picks";

const known = {
  tickers: new Set(["AKBNK", "GARAN", "ISCTR", "YKBNK", "HALKB"]),
  periods: new Set(["2026Q1", "2026Q2", "2026Q3"]),
  metrics: new Set(["npl_ratio", "roe"]),
};

describe("parseCompareQuery", () => {
  it("keeps known, de-duplicated tickers, capped at four", () => {
    expect(parseCompareQuery("?banks=akbnk,GARAN,AKBNK,NOPE,ISCTR,YKBNK,HALKB", known).picks)
      .toEqual(["AKBNK", "GARAN", "ISCTR", "YKBNK"]);
  });
  it("a single bank from a bank page is a valid matchup", () => {
    expect(parseCompareQuery("?banks=AKBNK", known)).toEqual({ picks: ["AKBNK"] });
  });
  it("drops invalid frame, quarter, view and metric", () => {
    expect(parseCompareQuery("?frame=x&q=2019Q1&view=grid&m=zzz", known)).toEqual({});
    expect(parseCompareQuery("?frame=types&q=2026Q2&view=time&m=roe", known))
      .toEqual({ frame: "types", quarter: "2026Q2", view: "time", metric: "roe" });
  });
});

describe("writeCompareQuery", () => {
  const base = { defaultPicks: ["AKBNK", "GARAN"], latest: "2026Q3", defaultMetric: "npl_ratio" };
  it("leaves defaults out and keeps other params", () => {
    expect(writeCompareQuery("?lang=tr", { ...base, picks: ["AKBNK", "GARAN"], frame: "all", quarter: "2026Q3", view: "snapshot", metric: "npl_ratio" }))
      .toBe("lang=tr");
  });
  it("round-trips a full state", () => {
    const qs = writeCompareQuery("", { ...base, picks: ["AKBNK", "HALKB"], frame: "majors", quarter: "2026Q2", view: "time", metric: "roe" });
    expect(parseCompareQuery(`?${qs}`, known)).toEqual({ picks: ["AKBNK", "HALKB"], frame: "majors", quarter: "2026Q2", view: "time", metric: "roe" });
  });
});

describe("latestCommonQuarter", () => {
  const periods = ["2026Q1", "2026Q2", "2026Q3"];
  const filed = new Map([
    ["AKBNK", new Set(periods)],
    ["GARAN", new Set(["2026Q1", "2026Q2"])],
  ]);
  it("steps back to the last quarter every pick filed", () => {
    expect(latestCommonQuarter(filed, ["AKBNK", "GARAN"], periods, "2026Q3")).toBe("2026Q2");
    expect(latestCommonQuarter(filed, ["AKBNK"], periods, "2026Q3")).toBe("2026Q3");
  });
  it("never goes past the chosen quarter, and is null with nothing shared", () => {
    expect(latestCommonQuarter(filed, ["AKBNK"], periods, "2026Q1")).toBe("2026Q1");
    expect(latestCommonQuarter(filed, ["AKBNK", "NONE"], periods, "2026Q3")).toBeNull();
  });
});
