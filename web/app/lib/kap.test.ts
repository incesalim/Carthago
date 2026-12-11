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
