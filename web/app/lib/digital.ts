/**
 * Data layer for /digital: TBB's quarterly digital, internet and mobile
 * banking statistics (sector-wide; no per-bank breakdown), from the tidy
 * `tbb_digital_stats` table populated by scripts/update_tbb_digital.py.
 *
 * Each series is pinned by its natural key (channel, segment, section_code,
 * unit, metric_slug). Counts of people and transactions come out in millions,
 * values in ₺ billion.
 *
 * `measure` says what a series counts; `unit` is only the key it is stored
 * under. The two differ in sections III.4, III.6 and IV, where the parser
 * stored transaction COUNTS under `volume_bn_try` as well: there `toplam` is
 * the count and `toplam_10` the value. Checked against TBB's own September
 * 2026 figures (instant loans 4.4 million for ₺559bn).
 */
import { cachedAll } from "./db";
import type { Pt } from "./findings";

type Unit = "persons_thousands" | "count_thousands" | "volume_bn_try";
interface Spec {
  channel: "digital" | "internet" | "mobile";
  segment: "individual" | "corporate" | "total";
  section: string;
  unit: Unit;
  slug: string;
  measure: "people" | "count" | "value";
}

const people = (channel: Spec["channel"], segment: Spec["segment"], section: string, slug: string): Spec =>
  ({ channel, segment, section, unit: "persons_thousands", slug, measure: "people" });
const count = (channel: Spec["channel"], section: string, slug: string, segment: Spec["segment"] = "total", unit: Unit = "count_thousands"): Spec =>
  ({ channel, segment, section, unit, slug, measure: "count" });
const value = (channel: Spec["channel"], section: string, slug: string, segment: Spec["segment"] = "total"): Spec =>
  ({ channel, segment, section, unit: "volume_bn_try", slug, measure: "value" });

const REGISTERED = "sistemde_kayitli_en_az_bir_kez_login_olmus_musteri_sayisi";
const LAST_YEAR = "sistemde_kayitli_son_1_yil_icinde_en_az_bir_kez_login_olmus_musteri_sayisi";
const INVEST = "yatirim_islemleri_devami_islem";

/** Youngest to oldest. Iterate this, never the keys of a label map: an
 *  integer-like key ("66") would sort first. */
export const AGE_GROUPS = ["0_17", "18_25", "26_35", "36_55", "56_65", "66"] as const;
export const AGE_LABELS: Record<(typeof AGE_GROUPS)[number], string> = {
  "0_17": "0–17", "18_25": "18–25", "26_35": "26–35", "36_55": "36–55", "56_65": "56–65", "66": "66+",
};

const SPECS = {
  // Customers
  mobActive: people("mobile", "total", "I", "aktif_musteri_sayisi"),
  intActive: people("internet", "total", "I", "aktif_musteri_sayisi"),
  mobRegistered: people("mobile", "total", "I", REGISTERED),
  intRegistered: people("internet", "total", "I", REGISTERED),
  mobLastYear: people("mobile", "total", "I", LAST_YEAR),
  indMobileOnly: people("digital", "individual", "I", "aktif_bireysel_musteri_sayisi_sadece_mobil_bankacilik_kullanan"),
  indBoth: people("digital", "individual", "I", "aktif_bireysel_musteri_sayisi_hem_internet_hem_mobil_bankacilik_kullanan"),
  indInternetOnly: people("digital", "individual", "I", "aktif_bireysel_musteri_sayisi_sadece_internet_bankaciligi_kullanan"),
  allActive: people("digital", "total", "I", "aktif_dijital_bankacilik_musteri_sayilari_toplam"),
  allMobileOnly: people("digital", "total", "I", "aktif_dijital_bankacilik_musteri_sayilari_sadece_mobil_bankacilik_kullanan"),
  allBoth: people("digital", "total", "I", "aktif_dijital_bankacilik_musteri_sayilari_hem_internet_hem_mobil_bankacilik_kullanan"),
  allInternetOnly: people("digital", "total", "I", "aktif_dijital_bankacilik_musteri_sayilari_sadece_internet_bankaciligi_kullanan"),
  men: people("digital", "individual", "II", "erkek_toplam"),
  women: people("digital", "individual", "II", "kadin_toplam"),
  ...(Object.fromEntries(AGE_GROUPS.map((g) => [`age_${g}`, people("digital", "individual", "III", `toplam_${g}_yas_grubu`)])) as Record<`age_${(typeof AGE_GROUPS)[number]}`, Spec>),
  // Transfers
  mobTransferN: count("mobile", "III.1", "toplam"),
  mobTransferV: value("mobile", "III.1", "toplam"),
  intTransferN: count("internet", "III.1", "toplam"),
  intTransferV: value("internet", "III.1", "toplam"),
  mobCorpTransferV: value("mobile", "III.1", "toplam", "corporate"),
  intCorpTransferV: value("internet", "III.1", "toplam", "corporate"),
  // Payments, investment, cards, other
  mobPaymentN: count("mobile", "III.2", "toplam"),
  mobPaymentV: value("mobile", "III.2", "toplam"),
  intPaymentV: value("internet", "III.2", "toplam"),
  mobBillN: count("mobile", "III.2", "fatura_odemeleri"),
  intBillN: count("internet", "III.2", "fatura_odemeleri"),
  mobInvestN: count("mobile", "III.3", `${INVEST}_adedi_toplam`),
  mobInvestV: value("mobile", "III.3", `${INVEST}_hacmi_toplam`),
  intInvestV: value("internet", "III.3", `${INVEST}_hacmi_toplam`),
  mobCardN: count("mobile", "III.4", "toplam", "total", "volume_bn_try"),
  mobCardV: value("mobile", "III.4", "toplam_10"),
  intCardV: value("internet", "III.4", "toplam_10"),
  mobPhonePayN: count("mobile", "III.5", "mobil_odemeler"),
  mobPhoneCashN: count("mobile", "III.5", "gerceklesen_para_cekme_islemleri"),
  mobOtherN: count("mobile", "III.6", "diger_finansal_islemler", "total", "volume_bn_try"),
  mobOtherV: value("mobile", "III.6", "diger_finansal_islemler_2"),
  intOtherV: value("internet", "III.5", "diger_finansal_islemler_2"),
  // Credit
  mobLoanApps: count("mobile", "II", "kredi_basvurusu"),
  mobCardApps: count("mobile", "II", "kredi_karti_ve_ek_kart_basvurusu"),
  mobInstantN: count("mobile", "IV", "anlik_kredi_kullandirimi", "total", "volume_bn_try"),
  mobInstantV: value("mobile", "IV", "anlik_kredi_kullanimi"),
} satisfies Record<string, Spec>;

export type DigitalSeries = keyof typeof SPECS;
export type DigitalBook = Record<DigitalSeries, Pt[]>;

const keyOf = (s: { channel: string; segment: string; section: string; unit: string; slug: string }) => `${s.channel}|${s.segment}|${s.section}|${s.unit}|${s.slug}`;
/** Thousand people or transactions → millions; ₺ billion stays. */
const SCALE: Record<Spec["measure"], number> = { people: 1 / 1000, count: 1 / 1000, value: 1 };
/** D1 binds at most 100 parameters per statement, five per series. */
const CHUNK = 20;

/** Every TBB series the page draws, oldest quarter first; a series D1 has no rows for is an empty list. */
export async function digitalBook(): Promise<DigitalBook> {
  const entries = Object.entries(SPECS) as [DigitalSeries, Spec][];
  const book = Object.fromEntries(entries.map(([code]) => [code, []])) as unknown as DigitalBook;
  const byKey = new Map(entries.map(([code, s]) => [keyOf(s), { code, scale: SCALE[s.measure] }]));
  const chunks = Array.from({ length: Math.ceil(entries.length / CHUNK) }, (_, i) => entries.slice(i * CHUNK, (i + 1) * CHUNK));
  const results = await Promise.all(chunks.map((part) => cachedAll<{ period: string; channel: string; segment: string; section: string; unit: string; slug: string; value: number | null }>(
    `SELECT period, channel, segment, section_code AS section, unit, metric_slug AS slug, value
       FROM tbb_digital_stats
      WHERE ${part.map(() => "(channel=? AND segment=? AND section_code=? AND unit=? AND metric_slug=?)").join(" OR ")}
      ORDER BY period`,
    part.flatMap(([, s]) => [s.channel, s.segment, s.section, s.unit, s.slug]),
  )));
  for (const r of results.flat()) {
    const hit = byKey.get(keyOf(r));
    if (hit) book[hit.code].push({ period: r.period, value: r.value == null ? null : r.value * hit.scale });
  }
  return book;
}
