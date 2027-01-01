import { describe, expect, it } from "vitest";
import { dayLabel, feedDays, feedForBank, quietSources, type FeedRow } from "./news-feed";

const row = (over: Partial<FeedRow>): FeedRow => ({
  source: "kap", external_id: over.title ?? "x", published_at: "2026-12-24T11:30:00+00:00", has_time: 1,
  outlet: "KAP", title: "x", title_en: null, url: "https://example.com/x", bank_tickers: null, ...over,
});
describe("feedDays", () => {
  it("groups by Turkey's day and shows Turkey time", () => {
    const d = feedDays([
      row({ title: "gece", published_at: "2026-12-23T21:30:00+00:00" }),
      row({ title: "akşam", published_at: "2026-12-23T20:59:00+00:00" }),
    ], "tr");
    expect(d.map((x) => [x.day, x.lines[0].time])).toEqual([["2026-12-24", "00:30"], ["2026-12-23", "23:59"]]);
    expect(d[0].label).toBe(dayLabel("2026-12-24", "tr"));
    expect(d[0].label).toMatch(/24 Aralık.*Perşembe/);
  });
  it("orders lines of the same minute by id, whatever order they arrive in", () => {
    const d = feedDays([
      row({ title: "bono", source: "tcmb_data", external_id: "TP.MKNETHAR.M8" }),
      row({ title: "rezerv", source: "tcmb_data", external_id: "TP.AB.TOPLAM" }),
    ], "tr");
    expect(d[0].lines.map((l) => l.title)).toEqual(["rezerv", "bono"]);
  });
  it("prints no time for a source that gives a date only", () => {
    expect(feedDays([row({ source: "bddk", has_time: 0 })], "tr")[0].lines[0].time).toBeNull();
  });
  it("opens our own chart as an internal link, in the reader's language", () => {
    const r = row({ source: "tcmb_data", title: "Rezerv", title_en: "Reserves", url: "https://carthago.app/liquidity" });
    expect(feedDays([r], "en")[0].lines[0]).toMatchObject({ internal: true, url: "/liquidity", title: "Reserves", lang: "en" });
    expect(feedDays([r], "tr")[0].lines[0]).toMatchObject({ title: "Rezerv", lang: "tr" });
  });
});

it("matches a bank by whole ticker, not by part of one", () => {
  const rows = [row({ title: "a", bank_tickers: "ZIRAATK" }), row({ title: "b", bank_tickers: "TEB,ZIRAAT" })];
  expect(feedForBank(rows, "ziraat", 5).map((r) => r.title)).toEqual(["b"]);
});

it("leaves out the KAP lines the page's filings list already has", () => {
  const rows = [
    row({ title: "Satış", external_id: "1", bank_tickers: "HALKB" }),
    row({ title: "Not", external_id: "2", bank_tickers: "HALKB" }),
    row({ title: "Karar", source: "bddk", external_id: "1", bank_tickers: "HALKB" }),
  ];
  expect(feedForBank(rows, "HALKB", 5, new Set(["1"])).map((r) => r.title)).toEqual(["Not", "Karar"]);
});

it("names a source only after it has been silent for a while", () => {
  const s = (label: string, failures: number) => ({ feed: label, label, checked_at: "", ok_at: null, failures });
  expect(quietSources([s("KAP", 1), s("AA", 0), s("Dünya", 6)]).map((x) => x.label)).toEqual(["Dünya"]);
});
