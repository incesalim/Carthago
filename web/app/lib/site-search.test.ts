import { describe, expect, it } from "vitest";
import { searchSite } from "./site-search";

const hrefs = (q: string) => searchSite(q).map((r) => r.href);

describe("searchSite", () => {
  it("finds a bank by ticker, name, and unaccented or Turkish-cased name", () => {
    expect(hrefs("akbnk")[0]).toBe("/banks/AKBNK");
    expect(hrefs("Akbank")[0]).toBe("/banks/AKBNK");
    expect(hrefs("is bankasi")[0]).toBe("/banks/ISCTR");
    expect(hrefs("İŞ BANKASI")[0]).toBe("/banks/ISCTR");
    expect(hrefs("isbankasi")[0]).toBe("/banks/ISCTR");
    expect(hrefs("vakif")).toContain("/banks/VAKBN");
    expect(hrefs("sekerbank")[0]).toBe("/banks/SKBNK");
    expect(hrefs("garanti")[0]).toBe("/banks/GARAN");
    expect(hrefs("akb")).toEqual(["/banks/AKBNK"]);
  });

  it("maps measure abbreviations in both languages to their chapter", () => {
    expect(hrefs("npl")[0]).toBe("/asset-quality");
    expect(hrefs("TGA")[0]).toBe("/asset-quality");
    expect(hrefs("takipteki")[0]).toBe("/asset-quality");
    expect(hrefs("syr")[0]).toBe("/capital");
    expect(hrefs("roe")[0]).toBe("/profitability");
    expect(hrefs("enflasyon")[0]).toBe("/economy/inflation");
  });

  it("finds a page by its translated title", () => {
    const tr = (s: string) => (s === "Ownership" ? "Ortaklık Yapısı" : s);
    expect(searchSite("ortaklik", tr).map((r) => r.href)).toContain("/ownership");
  });

  it("returns nothing for an empty query and caps the list", () => {
    expect(searchSite("  ")).toEqual([]);
    expect(searchSite("a").length).toBeLessThanOrEqual(8);
  });
});
