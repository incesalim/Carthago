import { describe, expect, it } from "vitest";
import type { HeroKind, HeroPick } from "./bank-overview";
import { heroHeadline } from "./bank-overview-copy";

const hero = (key: string, higherIsBetter: boolean, value: number, kind: HeroKind) =>
  ({ row: { spec: { key, higherIsBetter }, value, median: 3, rank: 8, n: 23, universe: "deposit" }, kind, streak: 7 }) as unknown as HeroPick;

describe("the bank headline", () => {
  it("is one whole English sentence, and says whether move and position agree", () => {
    const en = (...a: Parameters<typeof hero>) => heroHeadline(hero(...a), "en");
    expect(en("npl_ratio", false, 4, "worse_streak")).toBe("NPL ratio has risen for 7 quarters in a row and is above the peer median");
    expect(en("npl_ratio", false, 2, "worse_streak")).toBe("NPL ratio has risen for 7 quarters in a row but is still below the peer median");
    expect(en("roe", true, 4, "better_streak")).toBe("Return on equity has risen for 7 quarters in a row and is above the peer median");
    expect(en("total_assets", true, 2, "better_streak")).toBe("Total assets have risen for 7 quarters in a row but are below the peer median");
  });

  it("keeps the Turkish wording", () => {
    const tr = (...a: Parameters<typeof hero>) => heroHeadline(hero(...a), "tr");
    expect(tr("npl_ratio", false, 4, "worse_streak")).toBe("Takipteki kredi oranı 7 çeyrektir yükseliyor; emsal medyanın da üstünde");
    expect(tr("npl_ratio", false, 2, "worse_streak")).toBe("Takipteki kredi oranı 7 çeyrektir yükseliyor; hâlâ emsal medyanın altında");
    expect(tr("roe", true, 4, "better_streak")).toBe("Özkaynak kârlılığı 7 çeyrektir yükseliyor; emsal medyanın üstünde");
  });
});
