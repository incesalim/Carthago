import { describe, expect, it } from "vitest";
import { pct, pctPoss, trInCount } from "@/app/ownership/format";
import type { KapOwnershipRowWithBank } from "./kap";
import { buildOwnershipView, companyName } from "./ownership-view";

let seq = 0;
const row = (bank_ticker: string, item: "shareholder" | "subsidiary", holder: string, ratio_pct: number | null, extra: Partial<KapOwnershipRowWithBank> = {}): KapOwnershipRowWithBank => ({
  bank_ticker, item, seq: seq++, holder, share_tl: null, ratio_pct, voting_pct: null,
  as_of: "2026-12-01", currency: null, activity: null, relation: null, ...extra,
});
const bank = (v: ReturnType<typeof buildOwnershipView>, t: string) => v.banks.find((b) => b.ticker === t)!;

describe("buildOwnershipView — owners", () => {
  const rows = [
    row("ZIRAAT", "shareholder", "TÜRKİYE VARLIK FONU", 100), row("ZIRAAT", "shareholder", "TOPLAM", 100),
    row("TEB", "shareholder", "TEB HOLDİNG A.Ş.", 55), row("TEB", "shareholder", "BNPP YATIRIMLAR HOLDİNG A.Ş.", 45),
    row("AKBNK", "shareholder", "Diğer (Other)", 56), row("AKBNK", "shareholder", "HACI ÖMER SABANCI HOLDİNG ANONİM ŞİRKETİ", 40),
    row("AKBNK", "shareholder", "ZİRAAT PORTFÖY BIST LİKİT BANKA ENDEKSİ HİSSE SENEDİ YOĞUN BORSA YATIRIM FONU", 4),
  ];
  const v = buildOwnershipView(rows, { ZIRAAT: 600, TEB: 100, AKBNK: 300, ENPARA: 0 }, "tr");

  it("weights each stake by assets, and the four kinds add up to 100", () => {
    expect(v.totals!.state).toBeCloseTo(60);
    expect(v.totals!.foreign).toBeCloseTo(7.25);
    expect(v.totals!.private).toBeCloseTo(12 + 2.75);
    expect(v.totals!.rest).toBeCloseTo(18);
    expect(Object.values(v.totals!).reduce((a, b) => a + b, 0)).toBeCloseTo(100);
  });
  it("splits TEB Holding between its two owners", () => {
    expect(bank(v, "TEB").segments.map((s) => [s.owner, s.pct])).toEqual([["bnp", 72.5], ["colakoglu", 27.5]]);
  });
  it("never makes the residual or an index fund the largest owner", () => {
    expect(bank(v, "AKBNK").lead).toMatchObject({ owner: "sabanci", pct: 40 });
    expect(bank(v, "AKBNK").segments.at(-1)).toMatchObject({ kind: "rest", pct: 60 });
    expect(v.unmapped).toEqual([]);
  });
  it("names the banks without a form", () => expect(v.missing).toEqual(["ENPARA"]));

  it("shows an unlisted holder under its own name, without guessing its kind", () => {
    const u = buildOwnershipView([row("ODEA", "shareholder", "YENİ ORTAK HOLDİNG A.Ş.", 100)], { ODEA: 10 }, "tr");
    expect(u.totals).toMatchObject({ rest: 100, foreign: 0 });
    expect(bank(u, "ODEA").holders[0]).toMatchObject({ name: "Yeni Ortak Holding", kind: "rest" });
    expect(u.unmapped).toEqual([{ ticker: "ODEA", holder: "YENİ ORTAK HOLDİNG A.Ş.", pct: 100 }]);
  });
  it("still lists the banks when no assets are known", () => {
    const u = buildOwnershipView(rows, {}, "en");
    expect(u.totals).toBeNull();
    expect(u.banks).toHaveLength(3);
  });
});

describe("buildOwnershipView — what the banks own", () => {
  const owner = (t: string) => row(t, "shareholder", "TÜRKİYE VARLIK FONU", 100);
  it("joins the spellings of one shared institution", () => {
    const v = buildOwnershipView([
      owner("HALKB"), owner("VAKBN"), owner("AKBNK"),
      row("HALKB", "subsidiary", "KKB KREDİ KAYIT BÜROSU A.Ş.", 18), row("VAKBN", "subsidiary", "Kredi Kayıt Bürosu AŞ", 9), row("AKBNK", "subsidiary", "KREDİ KAYIT BÜROSU ANONİM ŞİRKETİ", 9),
      row("HALKB", "subsidiary", "İHRACAATI GELİŞTİRME A.Ş.", 1), row("VAKBN", "subsidiary", "İHRACATI GELİŞTİRME ANONİM ŞİRKETİ", 1),
    ], {}, "tr");
    expect(v.joint.map((j) => [j.id, j.links.length, j.total])).toEqual([["kkb", 3, 36], ["ige", 2, 2]]);
  });
  it("sorts companies into lines and takes the filed effective stake", () => {
    const v = buildOwnershipView([
      owner("GARAN"),
      row("GARAN", "subsidiary", "GARANTİ YATIRIM MENKUL KIYMETLER A.Ş.", 100), row("GARAN", "subsidiary", "GARANTİ FİNANSAL KİRALAMA A.Ş.", 99),
      row("GARAN", "subsidiary", "GARANTİ HOLDING B.V.", 0, { relation: "Bağlı ortaklık (doğrudan+dolaylı sahiplik oranı %100)" }),
      row("GARAN", "subsidiary", "ABC GAYRİMENKUL DEĞERLEME A.Ş.", null), row("GARAN", "subsidiary", "TOPLAM", 1),
    ], {}, "tr");
    const g = bank(v, "GARAN");
    expect(Object.keys(g.companies).sort()).toEqual(["broker", "lease", "other"]);
    expect(g.companies.other.map((c) => c.pct)).toEqual([100, null]);
    expect(g.nCompanies).toBe(4);
  });
  it("marks a company in liquidation", () => {
    expect(companyName("TASFİYE HALİNDE WORLD VAKIF UBB LTD.", "tr")).toBe("World Vakıf UBB (tasfiyede)");
    expect(companyName("TASFİYE HALİNDE WORLD VAKIF UBB LTD.", "en")).toBe("World Vakıf UBB (in liquidation)");
  });
});

describe("percent wording", () => {
  it("prints shares per language, and keeps missing apart from zero", () => {
    expect([pct(46.13, "tr"), pct(46.13, "en"), pct(100, "tr"), pct(99.99, "en"), pct(0.01, "tr"), pct(0, "en"), pct(null, "tr")])
      .toEqual(["%46,1", "46.1%", "%100", "100%", "<%0,1", "0%", "–"]);
  });
  it("takes the Turkish suffix from the digit spoken last", () => {
    expect([pctPoss(46.1), pctPoss(23), pctPoss(37), pctPoss(100), pctPoss(47.5, 1), pctPoss(20.04, 1)])
      .toEqual(["%46'sı", "%23'ü", "%37'si", "%100'ü", "%47,5'i", "%20'si"]);
    expect([14, 9, 16, 12, 10].map(trInCount)).toEqual(["14'ünde", "9'unda", "16'sında", "12'sinde", "10'unda"]);
  });
});
