import type { ChapterSpec } from "./ChapterJourney";

/**
 * The sector chapters on the front frame. Each opens with its measures from
 * lib/findings MEASURES (the first leads by default); "Continue" points into the
 * chapter's own sections below and to the bank-level views.
 */
export const CHAPTERS = {
  capital: {
    path: "/capital",
    crumb: { en: "Capital", tr: "Sermaye" },
    band: { en: "Capital at a glance", tr: "Sermaye özeti" },
    measures: ["car", "rwa"],
    next: [
      { label: { en: "Room to grow at BDDK's 12% target, bank by bank", tr: "BDDK'nın %12 hedefine göre büyüme alanı, banka banka" }, href: "#room" },
      { label: { en: "Capital composition: CET1, Tier 1 and total capital", tr: "Sermaye bileşimi: ana sermaye, birinci kuşak ve toplam sermaye" }, href: "#composition" },
      { label: { en: "Compare banks on CET1", tr: "Bankaları ana sermaye oranıyla karşılaştır" }, href: "/cross-bank?view=time&m=cet1" },
    ],
  },
  profitability: {
    path: "/profitability",
    crumb: { en: "Profitability", tr: "Kârlılık" },
    band: { en: "Profitability at a glance", tr: "Kârlılık özeti" },
    measures: ["roe", "roa", "nim", "opex"],
    next: [
      { label: { en: "The income statement, line by line", tr: "Gelir tablosu, kalem kalem" }, href: "#income" },
      { label: { en: "Margins and costs", tr: "Marjlar ve giderler" }, href: "#margins" },
      { label: { en: "Compare banks on cost to income", tr: "Bankaları gider/gelir oranıyla karşılaştır" }, href: "/cross-bank?view=time&m=cost_income" },
    ],
  },
  credit: {
    path: "/credit",
    crumb: { en: "Credit", tr: "Kredi" },
    band: { en: "Credit at a glance", tr: "Kredi özeti" },
    measures: ["credit", "creditTl", "fxLoans"],
    next: [
      { label: { en: "What drove growth: lira, foreign currency and prices", tr: "Büyümeyi ne sürükledi: TL, döviz ve fiyatlar" }, href: "#contributions" },
      { label: { en: "Retail lending and SME loans", tr: "Bireysel krediler ve KOBİ kredileri" }, href: "#retail" },
      { label: { en: "Real growth, after inflation", tr: "Enflasyondan arındırılmış reel büyüme" }, href: "#real-growth" },
    ],
  },
  funding: {
    path: "/funding",
    crumb: { en: "Funding and liquidity", tr: "Fonlama ve likidite" },
    band: { en: "Funding at a glance", tr: "Fonlama özeti" },
    measures: ["deposits", "fxDeposits", "ldr", "demand"],
    next: [
      { label: { en: "Deposits by currency and maturity", tr: "Para birimi ve vadeye göre mevduat" }, href: "#mix" },
      { label: { en: "Liquidity buffers", tr: "Likidite tamponları" }, href: "#buffers" },
      { label: { en: "Repricing gap", tr: "Yeniden fiyatlama açığı" }, href: "#repricing" },
    ],
  },
} satisfies Record<string, ChapterSpec>;
