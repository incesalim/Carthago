import { describe, expect, it } from "vitest";
import { holderShortName } from "./kap";

describe("holderShortName", () => {
  it("cases a foreign name in English, not with a dotless ı", () => {
    expect(holderShortName("BANCO BILBAO VIZCAYA ARGENTARIA S.A.")).toBe("Banco Bilbao Vizcaya Argentaria");
  });
  it("keeps Turkish casing for a Turkish name", () => {
    expect(holderShortName("AK PORTFÖY YÖNETİMİ A.Ş.")).toBe("Ak Portföy Yönetimi");
  });
});

import {
  disclosedShareholders,
  isResidualHolder,
  isTotalRow,
  largestDisclosedShareholder,
  titleCaseTr,
  type KapOwnershipRow,
} from "./kap";

let seq = 0;
const sh = (holder: string | null, ratio_pct: number | null): KapOwnershipRow => ({
  item: "shareholder", seq: seq++, holder, share_tl: null, ratio_pct, voting_pct: null,
  as_of: "2026-12-09", currency: null, activity: null, relation: null,
});

describe("ownership grid labels", () => {
  it("reads every filed spelling of the residual row, and no genuine name", () => {
    // The four labels in D1 today: "Diğer", "Diğer (Other)", "TOPLAM", "Toplam (Total)".
    for (const s of ["Diğer (Other)", "Diğer", "DİĞER", "DIGER", "diger", "  Diğer   (Other) ", "Diğer / Other",
      "DİĞER ORTAKLAR", "Halka Açık", "HALKA AÇIK KISIM", "Other", "Free float"]) {
      expect(isResidualHolder(s), s).toBe(true);
    }
    for (const s of ["TÜRKİYE VARLIK FONU", "HACI ÖMER SABANCI HOLDİNG ANONİM ŞİRKETİ",
      "Diğer Holding A.Ş.", "Halka Açık Yatırım Ortaklığı A.Ş.", "Toplam", "Toplam (Total)", "", null]) {
      expect(isResidualHolder(s), String(s)).toBe(false);
    }
  });
  it("reads the total line in Turkish and English, and not a company named Total", () => {
    for (const s of ["TOPLAM", "Toplam (Total)", "toplam", "TOPLAM:", "Genel Toplam", "Total"]) {
      expect(isTotalRow(s), s).toBe(true);
    }
    for (const s of ["TOTAL S.A.", "TotalEnergies", "Toplam Holding A.Ş.", "Diğer", null]) {
      expect(isTotalRow(s), String(s)).toBe(false);
    }
  });
  it("title-cases Turkish holders and keeps dotted abbreviations in capitals", () => {
    expect(titleCaseTr("T.C. HAZİNE VE MALİYE BAKANLIĞI")).toBe("T.C. Hazine ve Maliye Bakanlığı");
    expect(titleCaseTr("TÜRKİYE VAKIFLAR BANKASI T.A.O MEMUR")).toBe("Türkiye Vakıflar Bankası T.A.O Memur");
  });
  it("keeps initialisms in capitals and a mixed-case name as filed", () => {
    expect(titleCaseTr("ZİRAAT PORTFÖY BIST LİKİT BANKA ENDEKSİ")).toBe("Ziraat Portföy BIST Likit Banka Endeksi");
    expect(titleCaseTr("HSBC Middle East Holdings B.V.")).toBe("HSBC Middle East Holdings B.V.");
    expect(titleCaseTr("ADQ Financial Services LLC")).toBe("ADQ Financial Services LLC");
    expect(titleCaseTr("SAMRUK-KAZYNA INVEST LLP")).toBe("Samruk-Kazyna Invest LLP");
  });
});

describe("largest disclosed shareholder", () => {
  it("skips the residual and the total (Akbank's live grid)", () => {
    const rows = [
      sh("HACI ÖMER SABANCI HOLDİNG ANONİM ŞİRKETİ", 40.75),
      sh("ZİRAAT PORTFÖY BIST LİKİT BANKA ENDEKSİ HİSSE SENEDİ YOĞUN BORSA YATIRIM FONU", 3.43),
      sh("Diğer (Other)", 55.82),
      sh("Toplam (Total)", 100),
    ];
    const top = largestDisclosedShareholder(rows);
    expect(top?.holders.map((r) => r.holder)).toEqual(["HACI ÖMER SABANCI HOLDİNG ANONİM ŞİRKETİ"]);
    expect(top?.ratioPct).toBe(40.75);
    const split = disclosedShareholders(rows);
    expect(split.named).toHaveLength(2);
    expect(split.residual.map((r) => r.ratio_pct)).toEqual([55.82]);
    expect(split.total?.ratio_pct).toBe(100);
  });
  it("ranks by share, not grid order (PASHA files its 71.7% holder last)", () => {
    const top = largestDisclosedShareholder([
      sh("PASHA Bank OJSC", 28.2093), sh("Syed Shezad ABEDI", 0), sh("PASHA Financial Holding LLC", 71.7498), sh("TOPLAM", 100),
    ]);
    expect(top?.holders[0].holder).toBe("PASHA Financial Holding LLC");
  });
  it("returns null for a totals-only grid", () => {
    expect(largestDisclosedShareholder([sh("TOPLAM", 100)])).toBeNull();
    expect(disclosedShareholders([sh("TOPLAM", 100)]).named).toEqual([]);
  });
  it("returns null for a residual-only grid rather than calling the residual an owner", () => {
    expect(largestDisclosedShareholder([sh("Diğer (Other)", 100), sh("Toplam (Total)", 100)])).toBeNull();
  });
  it("never ranks a missing ratio as zero, and keeps it in the list", () => {
    expect(largestDisclosedShareholder([sh("A HOLDİNG A.Ş.", null), sh("TOPLAM", 100)])).toBeNull();
    const rows = [sh("A HOLDİNG A.Ş.", null), sh("B HOLDİNG A.Ş.", 12.5)];
    expect(largestDisclosedShareholder(rows)?.holders[0].holder).toBe("B HOLDİNG A.Ş.");
    const named = disclosedShareholders(rows).named;
    expect(named.map((r) => r.holder)).toEqual(["B HOLDİNG A.Ş.", "A HOLDİNG A.Ş."]);
    expect(named[1].ratio_pct).toBeNull();
  });
  it("does not crown a holder disclosed at exactly 0%", () => {
    expect(largestDisclosedShareholder([sh("A A.Ş.", 0), sh("Diğer", 100)])).toBeNull();
  });
  it("names every holder tied at the top, in filing order", () => {
    const top = largestDisclosedShareholder([
      sh("Islamic Development Bank", 8.36), sh("Wafra International Investment Company", 8.36), sh("Diğer", 83.28),
    ]);
    expect(top?.holders.map((r) => r.holder)).toEqual(["Islamic Development Bank", "Wafra International Investment Company"]);
    expect(top?.ratioPct).toBe(8.36);
  });
  it("keeps a genuine name that merely contains an aggregate word", () => {
    const top = largestDisclosedShareholder([sh("Diğer Holding A.Ş.", 30), sh("TOTAL S.A.", 20), sh("Diğer", 50)]);
    expect(top?.holders[0].holder).toBe("Diğer Holding A.Ş.");
    expect(disclosedShareholders([sh("TOTAL S.A.", 20)]).named).toHaveLength(1);
  });
});
