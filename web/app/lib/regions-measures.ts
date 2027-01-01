/**
 * The measures that open /regions on the front frame, in the shape lib/macro
 * defines (one national series each, quarterly), and the page's frame spec.
 */
import type { EconomySpec } from "@/app/components/front/EconomyFrame";
import type { MacroMeasure } from "./macro";

const BDDK = "https://www.bddk.org.tr";
const FINTURK = { en: "BDDK FinTürk; Carthago calculation", tr: "BDDK FinTürk; Carthago hesabı" };
const BOOKED = { en: "Counted in the province of the branch that books it.", tr: "Kaydı yapan şubenin bulunduğu ilde sayılır." };

export const REGIONS_MEASURES: Record<string, MacroMeasure> = {
  loans: {
    id: "loans", freq: "Q", unit: "pct", dp: 1, chgDp: 1, yoyMin: 0.5,
    label: { en: "İstanbul, loans", tr: "İstanbul, krediler" },
    metric: { en: "İstanbul's share of cash loans", tr: "İstanbul'un nakdi kredilerdeki payı" },
    subj: { en: "İstanbul's share of loans", tr: "İstanbul'un kredilerdeki payı" },
    note: BOOKED,
    def: { en: `Cash loans booked in İstanbul divided by all cash loans, branches abroad included. ${BOOKED.en}`, tr: `İstanbul'da kaydedilen nakdi kredilerin, yurt dışı şubeler dahil tüm nakdi kredilere oranı. ${BOOKED.tr}` },
    source: FINTURK, codes: [], original: BDDK,
  },
  deposits: {
    id: "deposits", freq: "Q", unit: "pct", dp: 1, chgDp: 1, yoyMin: 0.5,
    label: { en: "İstanbul, deposits", tr: "İstanbul, mevduat" },
    metric: { en: "İstanbul's share of deposits", tr: "İstanbul'un mevduattaki payı" },
    subj: { en: "İstanbul's share of deposits", tr: "İstanbul'un mevduattaki payı" },
    note: BOOKED,
    def: { en: `Deposits collected in İstanbul divided by all deposits, branches abroad included. ${BOOKED.en}`, tr: `İstanbul'da toplanan mevduatın, yurt dışı şubeler dahil tüm mevduata oranı. ${BOOKED.tr}` },
    source: FINTURK, codes: [], original: BDDK,
  },
  lenders: {
    id: "lenders", freq: "Q", unit: "num", dp: 0, chgDp: 0, yoyMin: 3,
    label: { en: "Net lending provinces", tr: "Net kredi alan iller" },
    metric: { en: "Provinces that borrow more than they save", tr: "Kredisi mevduatını aşan il sayısı" },
    subj: { en: "the number of provinces that borrow more than they save", tr: "kredisi mevduatını aşan il sayısı" },
    note: { en: "Provinces, out of 81, where loans exceed deposits.", tr: "81 il içinde, kredileri mevduatından büyük olanlar." },
    def: { en: `The number of provinces where cash loans are larger than deposits. ${BOOKED.en}`, tr: `Nakdi kredileri mevduatından büyük olan il sayısı. ${BOOKED.tr}` },
    source: FINTURK, unitText: { en: "Provinces", tr: "İl" }, codes: [], original: BDDK,
  },
  branches: {
    id: "branches", freq: "Q", unit: "num", dp: 0, chgDp: 0, yoyMin: 50,
    label: { en: "Branches", tr: "Şubeler" },
    metric: { en: "Bank branches in Türkiye", tr: "Türkiye'deki banka şubeleri" },
    subj: { en: "the number of bank branches", tr: "banka şubesi sayısı" },
    note: { en: "All 81 provinces, all banks.", tr: "81 ilin tamamı, tüm bankalar." },
    def: { en: "Bank branches in Türkiye's 81 provinces at quarter end. Branches abroad are not counted.", tr: "Türkiye'nin 81 ilindeki banka şubelerinin çeyrek sonu sayısı. Yurt dışı şubeler dahil değildir." },
    source: { en: "BDDK FinTürk", tr: "BDDK FinTürk" }, unitText: { en: "Branches", tr: "Şube" }, codes: [], original: BDDK,
  },
};

export const REGIONS_SPEC: EconomySpec = {
  path: "/regions",
  registry: REGIONS_MEASURES,
  crumbs: [{ href: "/", label: { en: "Banking sector", tr: "Bankacılık sektörü" } }, { label: { en: "Regions", tr: "Bölgeler" } }],
  band: { en: "Banking by province at a glance", tr: "İllere göre bankacılığın özeti" },
  measures: ["loans", "deposits", "lenders", "branches"],
  anchors: { loans: "#concentration", deposits: "#concentration", lenders: "#map", branches: "#map" },
  next: [
    { label: { en: "What banks lend for", tr: "Bankalar neye kredi veriyor" }, href: "/credit" },
    { label: { en: "Where their deposits come from", tr: "Mevduat ve fonlama" }, href: "/funding" },
  ],
};
