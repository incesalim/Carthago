import { describe, expect, it } from "vitest";
import type { BankMetricRow } from "./heatmap";
import type { BsLine } from "./bank-overview-data";
import { liabilityBucket, mixOf, pickHero, peerTable, stageTable, type PeerRow } from "./bank-overview";

// Ten deposit-bank tickers (BANK_TYPE_BY_TICKER 10005/6/7) so the class field is deep enough.
const DEPOSIT = ["ZIRAAT", "VAKBN", "HALKB", "GARAN", "YKBNK", "AKBNK", "ISCTR", "QNBFB", "DENIZ", "TEB"];
const QS = ["2024Q4", "2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3"];

function panel(npl: (bank: number, q: number) => number): BankMetricRow[] {
  const rows: BankMetricRow[] = [];
  DEPOSIT.forEach((t, b) =>
    QS.forEach((p, q) =>
      rows.push({ bank_ticker: t, period: p, total_assets: 1e8 * (b + 1), npl_ratio: npl(b, q), car: 15 + b, cet1: 12 + b } as unknown as BankMetricRow),
    ),
  );
  return rows;
}

describe("peer table", () => {
  it("ranks within the licence class, best first, and counts wrong-way runs", () => {
    // ZIRAAT's NPL rises every quarter; the others are flat at 1%..9%.
    const rows = peerTable(panel((b, q) => (b === 0 ? 0.01 + q * 0.002 : 0.01 * b)), "ZIRAAT", "2026Q3");
    const npl = rows.find((r) => r.spec.key === "npl_ratio") as PeerRow;
    expect(npl.universe).toBe("deposit");
    expect(npl.n).toBe(10);
    expect(npl.value).toBeCloseTo(2.4);
    expect(npl.worseStreak).toBe(7);
    expect(npl.rank).toBe(3); // 1% and 2% are better (lower)
    expect(npl.yoy).toBeCloseTo(0.8);
    const hero = pickHero(rows);
    expect(hero?.row.spec.key).toBe("npl_ratio");
    expect(hero?.kind).toBe("worse_streak");
  });

  it("prints one median: the chart's last quarter equals the stated median and middle half", () => {
    for (const r of peerTable(panel((b, q) => 0.01 * (b + 1) + q * 0.001), "ZIRAAT", "2026Q3")) {
      const last = r.bands[r.bands.length - 1];
      expect([last.lo, last.mid, last.hi]).toEqual([r.q1, r.median, r.q3]);
    }
  });

  it("never opens on size, and honours a chosen measure", () => {
    const rows = peerTable(panel((b) => 0.01 * (b + 1)), "ZIRAAT", "2026Q3");
    expect(pickHero(rows)?.row.spec.key).not.toBe("total_assets");
    expect(pickHero(rows, "car")?.row.spec.key).toBe("car");
  });
});

describe("balance-sheet mix", () => {
  it("reads funding buckets by name across templates", () => {
    expect(liabilityBucket("MEVDUAT (1)")).toBe("deposits");
    expect(liabilityBucket("KATILIM FONU")).toBe("deposits");
    expect(liabilityBucket("ÖZKAYNAKLAR (13)")).toBe("equity");
    expect(liabilityBucket("SHAREHOLDERS' EQUITY")).toBe("equity");
    expect(liabilityBucket("SERMAYE BENZERİ BORÇLANMA ARAÇLARI")).toBe("borrowed");
    expect(liabilityBucket("Para Piyasalarına Borçlar")).toBe("money_market");
    expect(liabilityBucket("KARŞILIKLAR")).toBe("other_liab");
  });

  it("closes both sides to total assets and finds amortised-cost securities by name", () => {
    const l = (statement: "assets" | "liabilities", hierarchy: string, item_name: string, amount: number): BsLine =>
      ({ bank_ticker: "KUVEYT", period: "2026Q3", statement, hierarchy, item_name, amount });
    // Participation layout: 2.3 = other amortised cost, 2.4 = expected losses.
    const m = mixOf([
      l("assets", "I.", "FİNANSAL VARLIKLAR", 400),
      l("assets", "1.1", "Nakit", 250),
      l("assets", "1.2", "GUD KZ", 50),
      l("assets", "1.3", "GUD DKG", 100),
      l("assets", "II.", "İTFA EDİLMİŞ", 500),
      l("assets", "2.1", "Krediler", 480),
      l("assets", "2.3", "İtfa Edilmiş Maliyeti ile Ölçülen Diğer Finansal Varlıklar", 60),
      l("assets", "2.4", "Beklenen Zarar Karşılıkları (-)", 40),
      l("assets", "X.", "DİĞER AKTİFLER", 100),
      l("liabilities", "I.", "KATILIM FONU", 650),
      l("liabilities", "II.", "ALINAN KREDİLER", 150),
      l("liabilities", "XIII.", "DİĞER YÜKÜMLÜLÜKLER", 110),
      l("liabilities", "XIV.", "ÖZKAYNAKLAR", 90),
    ]);
    expect(m).not.toBeNull();
    expect(m!.total).toBe(1000);
    expect(m!.loans).toBeCloseTo(0.44); // II. − other amortised cost
    expect(m!.securities).toBeCloseTo(0.21);
    expect(m!.cash).toBeCloseTo(0.25);
    expect(m!.loans + m!.securities + m!.cash + m!.other_assets).toBeCloseTo(1);
    expect(m!.deposits + m!.borrowed + m!.money_market + m!.issued + m!.other_liab + m!.equity).toBeCloseTo(1);
    expect(m!.ldr).toBeCloseTo(480 / 650);
  });
});

describe("loan stages", () => {
  it("ranks a lower problem-loan share and a higher coverage as better", () => {
    const st = DEPOSIT.map((t, i) => ({
      bank_ticker: t, period: "2026Q3", kind: "unconsolidated", period_type: "current",
      stage1_amount: 900 - i * 10, stage2_amount: 80 + i * 5, stage3_amount: 20 + i * 5, total_amount: 1000,
      stage1_ecl: null, stage2_ecl: null, stage3_ecl: null, total_ecl: null,
      stage1_coverage: 0.005, stage2_coverage: 0.05 + i * 0.01, stage3_coverage: 0.5 + i * 0.02,
    }));
    const t = stageTable(st, "ZIRAAT");
    const s2 = t!.rows.find((r) => r.stage === 2)!;
    expect(s2.share).toBeCloseTo(8);
    expect(s2.shareRank).toEqual({ rank: 1, n: 10 });
    expect(s2.coverageRank).toEqual({ rank: 10, n: 10 });
  });
});
