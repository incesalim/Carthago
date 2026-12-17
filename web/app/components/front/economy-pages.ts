import type { EconomySpec } from "./EconomyFrame";

/**
 * The economy section's pages on the front frame. Each opens with its measures
 * from lib/macro MACRO (the first leads by default); "Continue" points into the
 * page's own sections and onward.
 */
export const ECONOMY = {
  overview: {
    path: "/economy",
    band: { en: "The economy at a glance", tr: "Ekonomi özeti" },
    measures: ["cpi", "policy", "usdtry", "gdp", "caGdp", "budgetGdp"],
    history: true,
    anchors: { policy: "#stance", usdtry: "#lira" },
    next: [
      { label: { en: "Monetary stance: the policy rate against inflation", tr: "Para politikası duruşu: politika faizi ve enflasyon" }, href: "#stance" },
      { label: { en: "How banks price lira deposits and loans", tr: "Bankalar TL mevduat ve krediyi nasıl fiyatlıyor" }, href: "#pricing" },
      { label: { en: "Reserves, dollarisation and companies' FX exposure", tr: "Rezervler, dolarizasyon ve şirketlerin döviz pozisyonu" }, href: "#buffers" },
    ],
  },
  growth: {
    path: "/economy/economic-growth",
    crumb: { en: "Growth and jobs", tr: "Büyüme ve istihdam" },
    band: { en: "Growth and jobs at a glance", tr: "Büyüme ve istihdam özeti" },
    measures: ["gdp", "ip", "unemp", "employed"],
    anchors: { gdp: "#gdp" },
    next: [
      { label: { en: "What drove growth: demand components", tr: "Büyümeyi ne sürükledi: talep bileşenleri" }, href: "#drivers" },
      { label: { en: "Growth by sector of the economy", tr: "Sektörlere göre büyüme" }, href: "#sectors" },
      { label: { en: "Jobs and participation", tr: "İstihdam ve işgücüne katılım" }, href: "#jobs" },
    ],
  },
  inflation: {
    path: "/economy/inflation",
    crumb: { en: "Inflation", tr: "Enflasyon" },
    band: { en: "Inflation at a glance", tr: "Enflasyon özeti" },
    measures: ["cpi", "core", "ppi", "exp12m"],
    anchors: { cpi: "#headline" },
    next: [
      { label: { en: "Monthly prices and how broad the rise is", tr: "Aylık fiyatlar ve artışın yaygınlığı" }, href: "#monthly" },
      { label: { en: "Consumer prices by group", tr: "Gruplara göre tüketici fiyatları" }, href: "#groups" },
      { label: { en: "What markets expect", tr: "Piyasa beklentileri" }, href: "#expectations" },
    ],
  },
  bop: {
    path: "/economy/balance-of-payments",
    crumb: { en: "Balance of payments", tr: "Ödemeler dengesi" },
    band: { en: "The external balance at a glance", tr: "Dış denge özeti" },
    measures: ["ca12m", "caGdp", "caCore", "reserves"],
    anchors: { caGdp: "#current-account", reserves: "/economy#buffers" },
    next: [
      { label: { en: "How the deficit is financed", tr: "Açık nasıl finanse ediliyor" }, href: "#financing" },
      { label: { en: "What foreign investors did, month by month and week by week", tr: "Yabancı yatırımcı ne yaptı: aylık ve haftalık" }, href: "#portfolio" },
      { label: { en: "Borrowing from abroad, trade credit and deposits", tr: "Yurt dışından borçlanma, ticari kredi ve mevduat" }, href: "#borrowing" },
    ],
  },
  trade: {
    path: "/economy/foreign-trade",
    crumb: { en: "Foreign trade", tr: "Dış ticaret" },
    band: { en: "Foreign trade at a glance", tr: "Dış ticaret özeti" },
    measures: ["tradeBal", "exports", "imports", "coverage"],
    next: [
      { label: { en: "Exports and imports by type of good", tr: "Mal türüne göre ihracat ve ithalat" }, href: "#goods" },
      { label: { en: "The energy bill and terms of trade", tr: "Enerji faturası ve dış ticaret hadleri" }, href: "#energy" },
      { label: { en: "The current account", tr: "Cari denge" }, href: "/economy/balance-of-payments" },
    ],
  },
  budget: {
    path: "/economy/budget",
    crumb: { en: "Budget", tr: "Bütçe" },
    band: { en: "Public finances at a glance", tr: "Kamu maliyesi özeti" },
    measures: ["budgetGdp", "primaryGdp", "interestShare", "taxReal"],
    anchors: { budgetGdp: "#balance" },
    next: [
      { label: { en: "Revenue: taxes by type", tr: "Gelirler: türlerine göre vergiler" }, href: "#revenue" },
      { label: { en: "Spending by type", tr: "Türlerine göre harcamalar" }, href: "#spending" },
      { label: { en: "Two measures of the deficit", tr: "Açığın iki ölçüsü" }, href: "#bases" },
    ],
  },
} satisfies Record<string, EconomySpec>;
