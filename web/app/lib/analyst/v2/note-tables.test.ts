import { describe, expect, it } from "vitest";
import type { Queryable } from "../data";
import { EvidenceLog } from "./evidence";
import { runTool, type ToolContext } from "./tools";

/** A notes DB stand-in: one verdict per lane, rows only for the readable ones. */
function context(verdicts: Record<string, string> | null): { ctx: ToolContext; queries: string[] } {
  const queries: string[] = [];
  const db: Queryable = {
    all: async <T>(sql: string, binds: unknown[] = []): Promise<T[]> => {
      queries.push(sql);
      if (verdicts === null && sql.includes("notes.")) throw new Error("no such table");
      if (sql.includes("FROM notes.note_table_status WHERE lane")) {
        const v = verdicts?.[binds[0] as string];
        return (v ? [{ status: v, reasons: v === "contradicts" ? "rows 37/49 broken (Tasarruf)" : "anchor 3/3" }] : []) as T[];
      }
      if (sql.includes("FROM notes.note_table_status")) {
        return Object.entries(verdicts ?? {}).map(([lane, status]) => ({ lane, status, reasons: "" })) as T[];
      }
      if (sql.includes("FROM notes.bank_audit_deposit_maturity_full") || sql.includes("FROM notes.bank_audit_sector_full")) {
        return [{ bank_ticker: "GARAN", period: "2025Q4", kind: "consolidated", label: "Saving", amount: 100, page: 152, block_id: 3 }] as T[];
      }
      return [];
    },
  };
  return { queries, ctx: { db,
    snapshot: { id: "test-source", max_extracted_at: null, extraction_rows: 1 },
    log: new EvidenceLog(),
    defaults: { bank: "GARAN", period: "2025Q4", kind: "consolidated" } } };
}

describe("note tables are read only through their verdict", () => {
  it("verified rows come back with their page, without filing keys", async () => {
    const { ctx } = context({ deposit_maturity: "verified" });
    const rec = await runTool(ctx, "get_note_table", { lane: "deposit_maturity" });
    const data = rec.data as { status: string; rows: Record<string, unknown>[] };
    expect(data.status).toBe("verified");
    expect(data.rows[0].amount).toBe(100);
    expect(data.rows[0].bank_ticker).toBeUndefined();
    expect(rec.provenance.source_pages).toEqual([152]);
  });

  it("a quarantined table returns no figures and says why", async () => {
    const { ctx, queries } = context({ deposit_maturity: "contradicts" });
    const rec = await runTool(ctx, "get_note_table", { lane: "deposit_maturity" });
    expect((rec.data as { rows: unknown }).rows).toBeNull();
    expect(rec.warnings.join(" ")).toContain("QUARANTINED");
    expect(queries.some((q) => q.includes("bank_audit_deposit_maturity_full"))).toBe(false);
  });

  it("arithmetic-only rows carry the flag the analyst must repeat", async () => {
    const { ctx } = context({ sector: "arithmetic_only" });
    const rec = await runTool(ctx, "get_note_table", { lane: "sector" });
    expect((rec.data as { rows: unknown[] }).rows.length).toBe(1);
    expect(rec.warnings.join(" ")).toContain("only the note's own arithmetic");
  });

  it("an unvalidated or missing table is withheld", async () => {
    const { ctx } = context({ sector: "missing" });
    const rec = await runTool(ctx, "get_note_table", { lane: "sector" });
    expect((rec.data as { rows: unknown }).rows).toBeNull();
    const none = await runTool(context({}).ctx, "get_note_table", { lane: "sector" });
    expect((none.data as { status: string }).status).toBe("unvalidated");
  });

  it("an unknown lane is refused before any SQL", async () => {
    const { ctx } = context({});
    await expect(runTool(ctx, "get_note_table", { lane: "x; DROP TABLE y" })).rejects.toThrow();
  });

  it("no notes snapshot in the run reads as unavailable, not as an error", async () => {
    const { ctx } = context(null);
    const rec = await runTool(ctx, "list_note_tables", {});
    expect(rec.data).toBeNull();
    expect(rec.warnings.join(" ")).toContain("not loaded");
  });
});
