import { describe, expect, it } from "vitest";
import { filterSignals, formatSignalFact, groupByAge, signalAge } from "./model";
import { signalState, signalText, type SectorSignal } from "../../lib/sector-signals/types";

const fixture = (id: string, state: SectorSignal["state"], sector: SectorSignal["sector"]): SectorSignal => ({
  id, state, sector, title: signalText("Credit conditions", "İhtiyaç kredileri"),
  summary: signalText("Observed growth", "Gözlenen büyüme"), criterion: signalText("Below zero", "Sıfırın altında"),
  source: signalText("BDDK", "BDDK"), rule: "growth < 0", asOf: "2026-08-28", cadence: "weekly", href: "/credit#growth", facts: [],
});
const signals = [fixture("credit:a", "active", "credit"), fixture("credit:b", "unavailable", "credit"), fixture("capital:c", "clear", "capital")];

describe("signal research view", () => {
  it("intersects topic, state and Turkish search without treating missing data as a clear condition", () => {
    expect(filterSignals(signals, { sector: "credit", state: "active", query: "ihtiyaç" }, "tr").map(s => s.id)).toEqual(["credit:a"]);
    expect(filterSignals(signals, { sector: "credit", state: "clear", query: "" }, "tr")).toEqual([]);
    expect(filterSignals(signals, { sector: "all", state: "unavailable", query: "sıfır" }, "tr").map(s => s.id)).toEqual(["credit:b"]);
  });
  it("keeps full records and their source dates available in the filtered export", () => {
    const result = filterSignals(signals, { sector: "all", state: "all", query: "" }, "en");
    expect(JSON.parse(JSON.stringify(result))).toEqual(signals);
    expect(result[0]).toBe(signals[0]);
  });
  it("does not infer absence of a signal from unavailable inputs", () => {
    expect(signalState(false, false)).toBe("unavailable");
    expect(signalState(false, true)).toBe("unavailable");
    expect(signalState(true, false)).toBe("clear");
    expect(signalState(true, true)).toBe("active");
  });
  it("preserves small nonzero reconciliation amounts and the stated tolerance", () => {
    const fact = { key: "gap", label: signalText("Gap", "Fark"), value: 0.001, unit: "TRYtrn" as const, asOf: "2026-04" };
    expect(formatSignalFact(fact, "tr")).toBe("1,0 milyar TL");
    expect(formatSignalFact({ ...fact, value: -0.00001 }, "en")).toBe("−0.010 bn TRY");
    expect(formatSignalFact({ ...fact, value: null }, "tr")).toBe("—");
    expect(formatSignalFact({ ...fact, value: 0 }, "en")).toBe("0.0 bn TRY");
  });
});

describe("new versus running signals", () => {
  const withHistory = (id: string, cadence: SectorSignal["cadence"], asOf: string, since: string, run: number, complete = true, state: SectorSignal["state"] = "active"): SectorSignal => ({
    ...fixture(id, state, "credit"), cadence, asOf,
    history: { previous: run > 1 ? state : "clear", previousAsOf: null, run, since, complete },
  });
  it("calls a monthly signal new only when it started at the latest print", () => {
    expect(signalAge(withHistory("a", "monthly", "2026-10", "2026-10", 1))).toBe("new");
    expect(signalAge(withHistory("b", "monthly", "2026-10", "2026-09", 2))).toBe("persisting");
    // February is 28 days after January's end: still a month ago, not new.
    expect(signalAge(withHistory("c", "monthly", "2026-02", "2026-01", 2))).toBe("persisting");
    expect(signalAge(withHistory("d", "quarterly", "2026Q3", "2026Q3", 1))).toBe("new");
    expect(signalAge(withHistory("e", "quarterly", "2026Q3", "2026Q1", 3))).toBe("persisting");
  });
  it("calls a weekly signal new when it started within the last month", () => {
    expect(signalAge(withHistory("a", "weekly", "2026-12-18", "2026-12-11", 2))).toBe("new");
    expect(signalAge(withHistory("b", "weekly", "2026-11-27", "2026-10-30", 5))).toBe("new");
    expect(signalAge(withHistory("c", "weekly", "2026-12-11", "2026-09-04", 15))).toBe("persisting");
  });
  it("does not call a start new when the data simply begins there", () => {
    expect(signalAge(withHistory("a", "quarterly", "2026Q3", "2026Q3", 1, false))).toBe("unknown");
    expect(signalAge({ ...fixture("b", "active", "credit") })).toBe("unknown");
    expect(signalAge(withHistory("c", "monthly", "2026-10", "2020-01", 82, false))).toBe("persisting");
    expect(signalAge(withHistory("d", "monthly", "2026-10", "2026-10", 9, true, "clear"))).toBeNull();
  });
  it("orders each group by most recent start, keeping snapshot order on ties", () => {
    const list = [
      withHistory("old", "monthly", "2026-10", "2022-06", 53),
      withHistory("fresh", "weekly", "2026-12-18", "2026-12-11", 2),
      withHistory("mid-a", "weekly", "2026-12-11", "2026-09-04", 15),
      withHistory("mid-b", "weekly", "2026-12-11", "2026-09-04", 15),
    ];
    const { fresh, running } = groupByAge(list);
    expect(fresh.map(s => s.id)).toEqual(["fresh"]);
    expect(running.map(s => s.id)).toEqual(["mid-a", "mid-b", "old"]);
  });
});
