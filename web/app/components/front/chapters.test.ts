import { describe, expect, it } from "vitest";
import { CHAPTERS } from "./chapters";
import { parseChapter } from "./ChapterJourney";
import { FRONT_MEASURES, MEASURES } from "@/app/lib/findings";
import { LOADERS } from "@/app/lib/front-data";

describe("chapter openings", () => {
  it("every chapter measure is defined, loadable and belongs to its chapter", () => {
    for (const ch of Object.values(CHAPTERS)) {
      expect(ch.measures.length).toBeGreaterThan(0);
      for (const id of ch.measures) {
        expect(MEASURES[id], id).toBeDefined();
        expect(LOADERS[id], id).toBeTypeOf("function");
        expect(MEASURES[id].analysis, id).toBe(ch.path);
      }
    }
    for (const id of FRONT_MEASURES) expect(LOADERS[id], id).toBeTypeOf("function");
  });

  it("derived shares name their series and both languages", () => {
    for (const m of Object.values(MEASURES)) {
      for (const k of ["label", "metric", "subj", "def", "num", "den", "table"] as const) {
        expect(m[k].en, `${m.id}.${k}`).toBeTruthy();
        expect(m[k].tr, `${m.id}.${k}`).toBeTruthy();
      }
      if (m.parts) for (const c of [...m.parts.num, m.parts.den]) expect(c).toContain("{c}");
    }
  });

  it("reads the view from the URL and drops what does not belong", () => {
    const months = ["2026-08", "2026-09", "2026-10"];
    const v = parseChapter({ m: "rwa", asof: "2026-09", pin: "2026-08", src: "car", g: "state" }, CHAPTERS.capital, months, "2026-10");
    expect(v).toMatchObject({ m: "rwa", month: "2026-09", pin: "2026-08", src: "car", open: "state" });
    expect(v.q).toMatchObject({ m: "rwa", asof: "2026-09", pin: "2026-08" });
    // unknown measure → the chapter's first; a pin on or after the view month is dropped
    const d = parseChapter({ m: "npl", pin: "2026-10" }, CHAPTERS.capital, months, "2026-10");
    expect(d.m).toBe("car");
    expect(d.pin).toBeNull();
    expect(d.q.m).toBeUndefined();
    // a weekly lead takes no pin
    const w = parseChapter({ pin: "2026-08" }, CHAPTERS.credit, months, "2026-10");
    expect(w.m).toBe("credit");
    expect(w.pin).toBeNull();
  });
});
