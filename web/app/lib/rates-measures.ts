/**
 * The measures that open /rates on the front frame, in the shape lib/macro
 * defines (one national series each, weekly), and the page's frame spec.
 *
 * Bank rates come from the central bank's weekly survey. The policy rate, the
 * funding cost and the dollar are daily; `weekSample` keeps the last day of
 * each week so all six share a cadence without losing today's reading.
 */
import type { EconomySpec } from "@/app/components/front/EconomyFrame";
import type { Pt } from "./findings";
import type { MacroMeasure } from "./macro";

const EVDS = "https://evds3.tcmb.gov.tr";
const DAILY = { en: "TCMB, via EVDS, daily series", tr: "TCMB, EVDS üzerinden, günlük seri" };
const SURVEY = { en: "TCMB, via EVDS, weekly bank rate survey", tr: "TCMB, EVDS üzerinden, haftalık banka faizleri" };
const LAST_DAY = { en: "Each week shows its last published day.", tr: "Her hafta, yayımlanan son günüyle gösterilir." };

/** Last observation of each Monday-to-Sunday week, on its own date. Input sorted ascending. */
export function weekSample(pts: readonly Pt[]): Pt[] {
  const out: Pt[] = [];
  let prev: number | null = null;
  for (const p of pts) {
    if (p.value == null) continue;
    // 1970-01-01 was a Thursday, so day 4 (a Monday) starts week 1.
    const week = Math.floor((Date.parse(`${p.period.slice(0, 10)}T00:00:00Z`) / 86400000 + 3) / 7);
    if (week === prev) out[out.length - 1] = p;
    else out.push(p);
    prev = week;
  }
  return out;
}

export const RATES_MEASURES: Record<string, MacroMeasure> = {
  policy: {
    id: "policy", freq: "W", unit: "pct", dp: 2, chgDp: 2, yoyMin: 1,
    label: { en: "Policy rate", tr: "Politika faizi" },
    metric: { en: "CBRT policy rate, one-week repo", tr: "TCMB politika faizi, haftalık repo" },
    subj: { en: "the policy rate", tr: "politika faizi" },
    note: { en: "The central bank's one-week repo rate.", tr: "Merkez bankasının bir hafta vadeli repo faizi." },
    def: { en: `The CBRT's one-week repo auction rate. ${LAST_DAY.en}`, tr: `TCMB'nin bir hafta vadeli repo ihale faizi. ${LAST_DAY.tr}` },
    source: DAILY, codes: ["TP.PY.P02.1H"], original: EVDS,
  },
  funding: {
    id: "funding", freq: "W", unit: "pct", dp: 2, chgDp: 2, yoyMin: 1,
    label: { en: "CBRT funding cost", tr: "TCMB fonlama maliyeti" },
    metric: { en: "Average cost of CBRT funding", tr: "TCMB ağırlıklı ortalama fonlama maliyeti" },
    subj: { en: "the cost of central bank funding", tr: "TCMB'nin ortalama fonlama maliyeti" },
    note: { en: "What banks actually pay the central bank for lira.", tr: "Bankaların merkez bankasından aldığı liranın gerçek maliyeti." },
    def: { en: `The weighted average rate on all lira the CBRT lends to banks. It leaves the policy rate when the CBRT funds through other windows. ${LAST_DAY.en}`, tr: `TCMB'nin bankalara verdiği tüm liranın ağırlıklı ortalama faizi. TCMB başka kanallardan fonladığında politika faizinden ayrılır. ${LAST_DAY.tr}` },
    source: DAILY, codes: ["TP.APIFON4"], original: EVDS,
  },
  deposit: {
    id: "deposit", freq: "W", unit: "pct", dp: 2, chgDp: 2, yoyMin: 1,
    label: { en: "Lira deposit rate", tr: "TL mevduat faizi" },
    metric: { en: "New lira deposits, average rate", tr: "Yeni TL mevduat, ortalama faiz" },
    subj: { en: "the rate on new lira deposits", tr: "yeni TL mevduatın faizi" },
    note: { en: "All maturities, weighted average.", tr: "Tüm vadeler, ağırlıklı ortalama." },
    def: { en: "The average rate banks agreed on new lira time deposits in the week, across all maturities.", tr: "Bankaların hafta içinde açılan TL vadeli mevduata uyguladığı ağırlıklı ortalama faiz, tüm vadeler." },
    source: SURVEY, codes: ["TP.TRY.MT06"], original: EVDS,
  },
  loan: {
    id: "loan", freq: "W", unit: "pct", dp: 2, chgDp: 2, yoyMin: 1,
    label: { en: "Commercial loan rate", tr: "Ticari kredi faizi" },
    metric: { en: "New lira commercial loans, average rate", tr: "Yeni TL ticari krediler, ortalama faiz" },
    subj: { en: "the rate on new commercial loans", tr: "yeni ticari kredilerin faizi" },
    note: { en: "Lira loans to companies, new business.", tr: "Şirketlere yeni açılan TL krediler." },
    def: { en: "The average rate on lira commercial loans extended in the week.", tr: "Hafta içinde açılan TL ticari kredilerin ağırlıklı ortalama faizi." },
    source: SURVEY, codes: ["TP.KTF17"], original: EVDS,
  },
  spread: {
    id: "spread", freq: "W", unit: "pct", dp: 2, chgDp: 2, yoyMin: 1,
    label: { en: "Loan–deposit spread", tr: "Kredi–mevduat farkı" },
    metric: { en: "Lira loan rate less deposit rate, points", tr: "TL kredi faizi eksi mevduat faizi, puan" },
    subj: { en: "the gap between loan and deposit rates", tr: "kredi ile mevduat faizi arasındaki fark" },
    note: { en: "Commercial loans excluding overdrafts. Below zero, new deposits cost more than new loans earn.", tr: "Kredili mevduat hesabı ve kart hariç ticari krediler. Sıfırın altında yeni mevduat, yeni krediden pahalıdır." },
    def: { en: "The average rate on new lira commercial loans, excluding overdraft accounts and corporate cards, minus the average rate on new lira deposits, both in the same survey week.", tr: "Aynı anket haftasında, kredili mevduat hesabı ve kurumsal kartlar hariç yeni TL ticari kredi faizi eksi yeni TL mevduat faizi." },
    source: { en: "TCMB, via EVDS; Carthago calculation", tr: "TCMB, EVDS üzerinden; Carthago hesabı" },
    unitText: { en: "Percentage points", tr: "Yüzde puan" }, codes: ["TP.KTF18", "TP.TRY.MT06"], original: EVDS,
  },
  usd: {
    id: "usd", freq: "W", unit: "fx", dp: 2, chgDp: 1, yoyMin: 2,
    label: { en: "Dollar", tr: "Dolar" },
    metric: { en: "Lira per US dollar", tr: "Dolar/TL kuru" },
    subj: { en: "the dollar", tr: "dolar kuru" },
    note: { en: "CBRT buying rate. A higher figure is a weaker lira.", tr: "TCMB döviz alış kuru. Yükselen rakam, değer kaybeden liradır." },
    def: { en: `The CBRT's buying rate for one US dollar. ${LAST_DAY.en}`, tr: `TCMB'nin bir ABD doları için döviz alış kuru. ${LAST_DAY.tr}` },
    source: DAILY, codes: ["TP.DK.USD.A"], original: EVDS,
  },
};

export const RATES_SPEC: EconomySpec = {
  path: "/rates",
  registry: RATES_MEASURES,
  crumbs: [{ label: { en: "Markets and macro", tr: "Piyasalar ve makro" } }, { label: { en: "Rates", tr: "Faizler" } }],
  band: { en: "Rates at a glance", tr: "Faizlerin özeti" },
  measures: ["policy", "funding", "deposit", "loan", "spread", "usd"],
  anchors: { policy: "#policy", funding: "#policy", deposit: "#transmission", loan: "#transmission", spread: "#spreads", usd: "#lira" },
  next: [
    { label: { en: "Inflation and the real policy rate", tr: "Enflasyon ve reel politika faizi" }, href: "/economy/inflation" },
    { label: { en: "How banks fund themselves", tr: "Bankaların fonlaması" }, href: "/funding" },
  ],
};
