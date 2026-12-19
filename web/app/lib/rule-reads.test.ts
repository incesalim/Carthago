import { describe, expect, it, vi } from "vitest";

vi.mock("./db", () => ({ cachedAll: vi.fn() }));

import { readFacts, verdict, type RuleRead } from "./rule-reads";

const read = (date: string, facts: Record<string, number>, passed = true): RuleRead => ({
  externalId: `DUY-${date}`,
  date,
  facts,
  passed,
});

describe("readFacts", () => {
  it("names rates and eight-week caps as the page does", () => {
    const ext = {
      policy_rate: { prev: 38.5, new: 38 },
      overnight_lending: { prev: null, new: 41 },
      growth_caps: [
        { key: "sme", period: "eight_week", prev: 4.5, new: 5 },
        { key: "fx", period: "monthly", prev: 1, new: 0.5 },
        { key: "nope", period: "eight_week", prev: 1, new: 2 },
      ],
    };
    expect(readFacts(ext, "2026-11-20")).toEqual({ policy_rate: 38, on_lending: 41, "cap:sme": 5 });
  });

  it("ignores caps from before the eight-week regime", () => {
    const ext = { growth_caps: [{ key: "gpl", period: "eight_week", prev: 2, new: 1.5 }] };
    expect(readFacts(ext, "2024-07-20")).toEqual({});
  });

  it("survives a malformed extraction", () => {
    expect(readFacts(null, "2026-01-01")).toEqual({});
    expect(readFacts({ policy_rate: { new: "38" } }, "2026-01-01")).toEqual({});
  });
});

describe("verdict", () => {
  const reads = [
    read("2026-10-23", { policy_rate: 39.5 }),
    read("2026-12-11", { policy_rate: 38, on_lending: 41 }),
  ];

  it("agrees when the model read the same figure from the parser's release", () => {
    expect(verdict(reads, "policy_rate", 38, "2026-12-11")).toEqual({ state: "agree", date: "2026-12-11" });
  });

  it("flags a different figure and keeps the parser's", () => {
    expect(verdict(reads, "on_lending", 41.5, "2026-12-11")).toEqual({
      state: "disagree",
      model: 41,
      date: "2026-12-11",
    });
  });

  it("says nothing when the model's last statement predates the parser's release", () => {
    expect(verdict([read("2026-10-23", { policy_rate: 39.5 })], "policy_rate", 38, "2026-12-11")).toBeNull();
  });

  it("offers a model-only figure only from a reading that passed every gate", () => {
    expect(verdict(reads, "on_borrowing", null, "2026-12-11")).toBeNull();
    const withBorrowing = [...reads, read("2026-12-11", { on_borrowing: 35 })];
    expect(verdict(withBorrowing, "on_borrowing", null, "2026-12-11")).toEqual({
      state: "model_only",
      model: 35,
      date: "2026-12-11",
    });
    const flagged = [...reads, read("2026-12-11", { on_borrowing: 35 }, false)];
    expect(verdict(flagged, "on_borrowing", null, "2026-12-11")).toBeNull();
  });

  it("does not offer a superseded model-only figure", () => {
    const old = [read("2026-06-01", { on_borrowing: 40 })];
    expect(verdict(old, "on_borrowing", null, "2026-12-11")).toBeNull();
  });
});
