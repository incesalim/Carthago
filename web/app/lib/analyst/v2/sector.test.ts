/**
 * Sector-first reading: the 2026Q1 regression class (a fleet-wide CET1 fall
 * written up as one bank's capital problem) and the context-registry window.
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

import type { Queryable } from "../data";
import { EvidenceLog } from "./evidence";
import type { Finding } from "./findings";
import {
  buildSectorGate, classifyMove, contextForPeriod, contextWindow, metricsTouched,
  type ContextRegistry,
} from "./sector";
import { runTool, snapshotIdOf, type ToolContext } from "./tools";
import { verifyFindings } from "./verifier";

const REAL_REGISTRY = JSON.parse(
  readFileSync(resolve(__dirname, "../../../../../data/context/turkiye_baglam.json"), "utf-8"),
) as ContextRegistry;

const allDeposit = () => "deposit";

/** 36 banks; 32 lose CET1 between 2025Q4 and 2026Q1 (as the fleet did). */
function fleetCet1(): { q4: Map<string, number>; q1: Map<string, number> } {
  const q4 = new Map<string, number>();
  const q1 = new Map<string, number>();
  for (let i = 0; i < 36; i++) {
    const t = `BK${String(i).padStart(2, "0")}`;
    q4.set(t, 14 + (i % 5));
    q1.set(t, i < 32 ? 14 + (i % 5) - (1.5 + (i % 4) * 0.5) : 14 + (i % 5) + 0.4);
  }
  q4.set("SUBJ", 14.99);
  q1.set("SUBJ", 11.71);
  return { q4, q1 };
}

describe("classifyMove", () => {
  it("calls a move most banks shared sector-wide and spells the residual", () => {
    const { q4, q1 } = fleetCet1();
    const m = classifyMove("cet1_ratio", "qoq", "SUBJ", "2026Q1", "unconsolidated", q1, q4, allDeposit);
    expect(m.base_period).toBe("2025Q4");
    expect(m.classification).toBe("sector_wide");
    expect(m.bank_direction).toBe("down");
    expect(m.bank_change).toBe(-3.28);
    expect(m.fleet.reporting_banks).toBe(37);
    expect(m.fleet.down).toBe(33);
    expect(m.reading).toMatch(/fell at 33 of 37 banks/);
    expect(m.reading).toMatch(/sector-wide move/);
    expect(m.residual_vs_median).not.toBeNull();
  });

  it("admits a bank-specific story when the fleet did not move together", () => {
    const q4 = new Map<string, number>();
    const q1 = new Map<string, number>();
    for (let i = 0; i < 20; i++) {
      q4.set(`B${i}`, 3);
      q1.set(`B${i}`, i % 2 ? 3.4 : 2.6);
    }
    q4.set("SUBJ", 3);
    q1.set("SUBJ", 4.2);
    const m = classifyMove("npl_ratio_pct", "qoq", "SUBJ", "2026Q3", "consolidated", q1, q4, allDeposit);
    expect(m.classification).toBe("mixed");
    expect(m.position).toBe("moved_more_than_most");
    expect(m.reading).toMatch(/bank-specific explanation is admissible/);
  });

  it("refuses a reading on too few reporters or a missing bank value", () => {
    const q4 = new Map([["A", 1], ["B", 2]]);
    const q1 = new Map([["A", 0.5], ["B", 1.5]]);
    expect(classifyMove("cet1_ratio", "qoq", "A", "2026Q1", "consolidated", q1, q4, allDeposit).classification).toBe("insufficient_data");
    const { q4: f4, q1: f1 } = fleetCet1();
    f1.delete("SUBJ");
    const m = classifyMove("cet1_ratio", "qoq", "SUBJ", "2026Q1", "consolidated", f1, f4, allDeposit);
    expect(m.classification).toBe("insufficient_data");
    expect(m.bank_change).toBeNull();
  });

  it("measures amounts as growth, not points", () => {
    const q4 = new Map<string, number>();
    const q1 = new Map<string, number>();
    for (let i = 0; i < 12; i++) {
      q4.set(`B${i}`, 1000);
      q1.set(`B${i}`, 1235);
    }
    const m = classifyMove("total_rwa", "qoq", "B0", "2026Q1", "unconsolidated", q1, q4, allDeposit);
    expect(m.unit).toBe("pct");
    expect(m.bank_change).toBe(23.5);
    expect(m.reading).toMatch(/grew at 12 of 12 banks/);
  });
});

describe("context registry window", () => {
  it("opens one quarter back so a 31 December end shows in Q1", () => {
    expect(contextWindow("2026Q1")).toEqual({ from: "2025-10-01", to: "2026-03-31" });
    expect(contextWindow("2025Q3")).toEqual({ from: "2025-04-01", to: "2025-09-30" });
  });

  it("finds the end of the fixed-FX RWA forbearance for 2026Q1 capital (the real registry)", () => {
    const res = contextForPeriod(REAL_REGISTRY, "2026Q1", ["sermaye_yeterliligi", "risk_agirligi", "ozkaynak"]);
    const hit = res.changes.find((c) => c.id === "2020-03-23-syr-kur-mdm-esnekligi");
    expect(hit).toBeDefined();
    expect(hit!.why_in_window).toContain("ended 2025-12-31");
    expect(hit!.analyst_note).toMatch(/2026-Q1/);
    expect(res.regime?.id).toBe("rejim-2024-12-kontrollu-gevseme");
  });

  it("filters by affects", () => {
    // The regime in force when the quarter ended, not one that ended inside the window.
    expect(contextForPeriod(REAL_REGISTRY, "2025Q1").regime?.id).toBe("rejim-2024-12-kontrollu-gevseme");
    expect(contextForPeriod(REAL_REGISTRY, "2023Q2").regime?.id).toBe("rejim-2023-06-normallesme");
    expect(contextForPeriod(REAL_REGISTRY, "2022Q4").regime?.id).toBe("rejim-2021-03-liralasma");
    const all = contextForPeriod(REAL_REGISTRY, "2026Q1").changes.length;
    const cards = contextForPeriod(REAL_REGISTRY, "2026Q1", ["kredi_karti"]).changes;
    expect(cards.length).toBeLessThan(all);
    for (const c of cards) expect(c.affects).toContain("kredi_karti");
  });
});

describe("metricsTouched", () => {
  it("reads claim subjects and thesis wording", () => {
    const t = metricsTouched([{ subject: { metric: "cet1_ratio" } }], "RWA grew faster than capital");
    expect([...t].sort()).toEqual(["cet1_ratio", "total_rwa"]);
    expect([...metricsTouched([], "The NPL ratio rose and coverage fell")].sort()).toEqual(["npl_ratio_pct", "stage3_coverage_pct"]);
    expect(metricsTouched([], "Fee income grew").size).toBe(0);
  });
});

/* ------------------------------------------------ tools + verifier gate */

function fleetDb(): Queryable {
  const { q4, q1 } = fleetCet1();
  return {
    all: async <T>(sql: string, binds: unknown[] = []): Promise<T[]> => {
      if (/MAX\(extracted_at\)/.test(sql)) return [{ m: "2026-12-01T00:00:00", n: 1200 }] as T[];
      if (/FROM bank_audit_capital/.test(sql)) {
        const src = binds[0] === "2026Q1" ? q1 : binds[0] === "2025Q4" ? q4 : null;
        if (!src) return [] as T[];
        return [...src.entries()].map(([bank_ticker, cet1_ratio]) => ({
          bank_ticker, cet1_ratio, capital_adequacy_ratio: null, total_rwa: null, cet1_capital: null,
        })) as T[];
      }
      return [] as T[];
    },
  };
}

async function gateCtx(): Promise<ToolContext> {
  const db = fleetDb();
  return {
    db,
    snapshot: await snapshotIdOf(db),
    log: new EvidenceLog(),
    defaults: { bank: "SUBJ", period: "2026Q1", kind: "unconsolidated" },
    contextRegistry: REAL_REGISTRY,
  };
}

function capitalFinding(evidenceIds: string[], counter: string[] = []): Finding {
  return {
    finding_id: "F1", bank: "SUBJ", period: "2026Q1", kind: "unconsolidated",
    classification: "interpretation",
    thesis: "CET1 fell to 11.71 from 14.99.",
    materiality_rationale: "largest capital move in the stored history",
    confidence: "medium",
    claims: [{
      claim_id: "F1.c1", claim_kind: "change",
      subject: { bank: "SUBJ", period: "2026Q1", kind: "unconsolidated", statement: "capital", metric: "cet1_ratio" },
      change: { from_period: "2025Q4", from_value: 14.99, to_value: 11.71, delta: -3.28 },
      evidence_ids: evidenceIds,
    }],
    counterevidence: counter.length ? [{ evidence_ids: counter, note: "fleet and registry" }] : [],
    caveats: [], missing: [], source_pages: [],
  };
}

describe("sector gate in the verifier", () => {
  it("fails a capital finding that ignores a sector-wide move and a rule change, passes once both are cited", async () => {
    const c = await gateCtx();
    const move = await runTool(c, "compare_sector_move", { metric: "cet1_ratio" });
    expect((move.data as { classification: string }).classification).toBe("sector_wide");
    const ctxRec = await runTool(c, "get_context_registry", { metric: "cet1_ratio" });
    expect(JSON.stringify(ctxRec.data)).toContain("2020-03-23-syr-kur-mdm-esnekligi");

    const gate = buildSectorGate([move.data as never], REAL_REGISTRY, "2026Q1");
    expect(gate[0].context_ids).toContain("2020-03-23-syr-kur-mdm-esnekligi");

    // The bank's own history only — the 2026Q1 memo's evidence.
    const own = { ...move, evidence_id: "Eown", tool: "get_row_history", args: { statement: "capital" }, data: [{ period: "2025Q4", cet1_ratio: 14.99 }, { period: "2026Q1", cet1_ratio: 11.71 }] };
    c.log.add(own as never);
    const bad = verifyFindings([capitalFinding(["Eown"])], c.log, c.defaults, { sectorGate: gate });
    expect(bad.findings[0].verdict).toBe("fail");
    const names = bad.findings[0].checks.filter((k) => !k.ok).map((k) => k.check);
    expect(names).toContain("sector_move_cited: cet1_ratio");
    expect(names).toContain("context_cited: cet1_ratio");

    const good = verifyFindings([capitalFinding(["Eown"], [move.evidence_id, ctxRec.evidence_id])], c.log, c.defaults, { sectorGate: gate });
    expect(good.findings[0].checks.filter((k) => !k.ok && k.check.startsWith("sector") || !k.ok && k.check.startsWith("context"))).toEqual([]);
  });

  it("leaves findings alone when no gate is supplied", async () => {
    const c = await gateCtx();
    const own = { evidence_id: "Eown", tool: "get_row_history", args: {}, provenance: { snapshot: c.snapshot.id, tables: [], bank: "SUBJ", period: null, kind: "unconsolidated", source_pages: [] }, validation_warnings: [], warnings: [], rows_returned: 2, data: [{ cet1_ratio: 14.99 }, { cet1_ratio: 11.71 }] };
    c.log.add(own as never);
    const r = verifyFindings([capitalFinding(["Eown"])], c.log, c.defaults);
    expect(r.findings[0].checks.some((k) => k.check.startsWith("sector_move_cited"))).toBe(false);
  });

  it("reports an unloaded registry as unknown, not absent", async () => {
    const c = await gateCtx();
    c.contextRegistry = null;
    const r = await runTool(c, "get_context_registry", {});
    expect(r.warnings.join(" ")).toMatch(/unknown, not absent/);
  });
});
