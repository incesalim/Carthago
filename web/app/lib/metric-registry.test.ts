import { describe, expect, it } from "vitest";
import tr from "@/i18n/tr.json";
import { createText } from "@/i18n/text";
import { METRICS, metricCaption, type MetricDef } from "./metric-registry";

describe("metric registry", () => {
  it("builds one caption from the definition", () => {
    expect(metricCaption("roe")).toBe(
      "%, monthly, trailing 12 months, from the published YTD ratio · net profit / average equity · BDDK monthly bulletin, Table 15",
    );
    expect(metricCaption("npl_ratio")).toBe("%, monthly · non-performing / total cash loans, gross · BDDK monthly bulletin, Table 15");
  });

  it("translates the caption part by part", () => {
    const tx = createText("tr");
    expect(metricCaption("cost_income", tx)).toBe(
      "%, aylık, son 12 ay · faiz dışı giderler / (net faiz geliri + faiz dışı gelirler), sektör · BDDK aylık bülteni, gelir tablosu",
    );
  });

  it("has a Turkish entry for every registered string", () => {
    const catalogue = tr as Record<string, string>;
    const missing = Object.values(METRICS as Record<string, MetricDef>).flatMap((m) =>
      [m.label, m.cadence, m.window, m.basis, m.source].filter((s): s is string => !!s && !(s in catalogue)),
    );
    expect(missing).toEqual([]);
  });
});
