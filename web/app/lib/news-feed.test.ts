import { describe, expect, it } from "vitest";
import { dayLabel, feedDays, feedForBank, groupStories, isSameStory, quietSources, storyWords, type FeedRow } from "./news-feed";

const row = (over: Partial<FeedRow>): FeedRow => ({
  source: "press", external_id: over.title ?? "x", published_at: "2026-12-24T11:30:00+00:00", has_time: 1,
  outlet: "Dünya", title: "x", title_en: null, url: "https://example.com/x", bank_tickers: null, ...over,
});
const same = (a: string, b: string) => isSameStory(storyWords(a), storyWords(b));

// Real headlines, 22-24 Dec 2026.
describe("the same story in several papers", () => {
  it.each([
    ["Halkbank Genel Müdürü Özdil dezenflasyon sürecinde hızlanma bekliyor", "Halkbank Genel Müdürü Özdil: Dezenflasyon süreci hızlanacak"],
    ["BDDK'dan kredi ve kredi kartı düzenlemesi: Vade ve limitler değişti", "BDDK'dan kredi ve kredi kartı düzenlemesi:Tüketici kredilerinde vade sınırları değişti"],
  ])("merges %s", (a, b) => expect(same(a, b)).toBe(true));

  it.each([
    ["Halkbank Genel Müdürü Özdil dezenflasyon sürecinde hızlanma bekliyor", "QNB Türkiye'den 2027 bankacılık sektörü öngörüsü: Öz kaynak karlılığı yüzde 25"],
    ["Kuveyt Türk’ten 10 Milyar TL’lik Kaynak Adımı: Sırada 100 Milyar TL’lik Tavan Var", "Kuveyt Türk çalışanlarının fikirleri Yapay Zeka Laboratuvarı ile değere dönüşüyor"],
    ["TCMB aralık ayı Hanehalkı Beklenti Anketi'ni yayımladı", "TCMB \"Sektörel Enflasyon Beklentileri\"ni yayımladı"],
    ["Garanti BBVA'dan 500 milyon dolarlık sendikasyon kredisi", "Akbank'tan 700 milyon dolarlık sendikasyon kredisi"],
  ])("keeps apart %s", (a, b) => expect(same(a, b)).toBe(false));

  // The threshold errs towards two lines: a story told twice costs a line, two
  // stories merged hide one. This pair is one it misses.
  it("leaves a loosely reworded story apart", () => {
    expect(same("Fitch ve S&P'den Türkiye için 2027 öngörüleri",
      "S&P ve Fitch'ten Türkiye için 2027 tahminleri: Faizde aynı rakamı işaret ettiler")).toBe(false);
  });

  it("keeps the earliest headline and never merges official lines", () => {
    const t = "BDDK kredi kartı limitlerini yeniden düzenledi";
    const s = groupStories([
      row({ title: t, outlet: "AA", published_at: "2026-12-24T12:00:00+00:00", external_id: "2" }),
      row({ title: t, outlet: "Dünya", published_at: "2026-12-24T11:00:00+00:00", external_id: "1" }),
      row({ title: t, source: "bddk", outlet: "BDDK", external_id: "a" }),
      row({ title: t, source: "bddk", outlet: "BDDK", external_id: "b" }),
    ]);
    expect(s).toHaveLength(3);
    const press = s.find((x) => x.row.source === "press")!;
    expect([press.row.outlet, press.also.map((a) => a.outlet)]).toEqual(["Dünya", ["AA"]]);
  });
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
  it("puts the source before the papers quoting it at the same minute", () => {
    const d = feedDays([
      row({ title: "haber" }),
      row({ title: "bono", source: "tcmb_data", external_id: "TP.MKNETHAR.M8" }),
      row({ title: "rezerv", source: "tcmb_data", external_id: "TP.AB.TOPLAM" }),
    ], "tr");
    expect(d[0].lines.map((l) => l.title)).toEqual(["rezerv", "bono", "haber"]);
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
  expect(feedForBank(rows, "ziraat", 5).map((s) => s.row.title)).toEqual(["b"]);
});

it("shows a bank's KAP line unless its filings list already has it, and a story once", () => {
  const t = "Halkbank Genel Müdürü Özdil dezenflasyon sürecinde hızlanma bekliyor";
  const rows = [
    row({ title: "Satış", source: "kap", external_id: "1", outlet: "KAP", bank_tickers: "HALKB" }),
    row({ title: "Not", source: "kap", external_id: "2", outlet: "KAP", bank_tickers: "HALKB" }),
    row({ title: t, external_id: "a", outlet: "AA", bank_tickers: "HALKB" }),
    row({ title: t, external_id: "b", outlet: "Bloomberg HT", bank_tickers: "HALKB" }),
  ];
  const got = feedForBank(rows, "HALKB", 5, new Set(["1"]));
  expect(got.map((s) => [s.row.title, s.also.length])).toEqual([["Not", 0], [t, 1]]);
});

it("names a source only after it has been silent for a while", () => {
  const s = (label: string, failures: number) => ({ feed: label, label, checked_at: "", ok_at: null, failures });
  expect(quietSources([s("KAP", 1), s("AA", 0), s("Dünya", 6)]).map((x) => x.label)).toEqual(["Dünya"]);
});
