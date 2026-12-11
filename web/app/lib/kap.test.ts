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

import { isFreeFloatHolder, titleCaseTr } from "./kap";

describe("ownership labels", () => {
  it("reads KAP's glossed free-float row as free float", () => {
    expect(isFreeFloatHolder("Diğer (Other)")).toBe(true);
    expect(isFreeFloatHolder("DİĞER")).toBe(true);
    expect(isFreeFloatHolder("TÜRKİYE VARLIK FONU")).toBe(false);
  });
  it("title-cases Turkish holders and keeps dotted abbreviations in capitals", () => {
    expect(titleCaseTr("T.C. HAZİNE VE MALİYE BAKANLIĞI")).toBe("T.C. Hazine ve Maliye Bakanlığı");
    expect(titleCaseTr("TÜRKİYE VAKIFLAR BANKASI T.A.O MEMUR")).toBe("Türkiye Vakıflar Bankası T.A.O Memur");
  });
});
