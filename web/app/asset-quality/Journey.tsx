import Link from "next/link";
import type { ReactNode } from "react";
import {
  MEASURES, monthLong, monthShort, pct, pp, quarterLong, quarterShort, signed, trAbl, trDat, trPoss, type Analysis, type Compare, type GroupId, type Locale, type Pt,
} from "@/app/lib/findings";
import { analyseAt, type FrontSeries } from "@/app/lib/front-data";
import { quarterEnd, quarterEndingBy, type ProvisionMonth, type StageQuarter } from "@/app/lib/aq-journey";
import {
  Band, Dateline, Lead, SourceDrawer, SourceLink, WhoMoved, hrefWith, queryWithout, measureSpec, UI, type BandItem, type DrawerSpec, type Query,
} from "@/app/components/front/front-parts";
import { FrontChart } from "@/app/components/front/FrontChart";
import s from "@/app/components/front/front.module.css";

/**
 * The Asset Quality journey (build spec 2026-12-11, approved 2026-12-12):
 * the NPL ratio leads; a band of four measures; "Who moved?" on the NPL ratio
 * or coverage; provisions, with the arithmetic that makes coverage; the
 * audited stage table, kept apart from the bulletin; and the sources.
 *
 * Findings speak about the view month. A pinned month moves the readouts,
 * the arithmetic, the tables and "Who moved?"; the audited section follows it
 * to the quarter that ended by then.
 */

const PATH = "/asset-quality";

const W = {
  en: {
    crumb: ["Sector", "Asset quality"],
    band: "Asset quality at a glance",
    monthlySrc: "Monthly · BDDK bulletin", auditSrc: "Quarterly · audited statements",
    stage2Share: "Stage 2 share", stage2Cov: "Stage 2 coverage",
    provKicker: "Provisions · monthly bulletin",
    provTitleFlat: (v: string, y: string) => `Provisions cover ${v} of non-performing loans, about the same as a year earlier (${y})`,
    provTitleMove: (v: string, d: string, up: boolean) => `Provisions cover ${v} of non-performing loans, ${d} points ${up ? "more" : "less"} than a year earlier`,
    provTitleLevel: (v: string) => `Provisions cover ${v} of non-performing loans`,
    provDek: (n: string, nUp: boolean, e: string, eUp: boolean) => `Non-performing loans were ${n} ${nUp ? "higher" : "lower"} than a year earlier; Stage 3 provisions ${e} ${eUp ? "higher" : "lower"}.`,
    covChart: "Coverage of non-performing loans",
    atMonth: (m: string) => `At ${m}`,
    arith: ["Stage 3 provisions", "Non-performing loans, gross", "Coverage"],
    arithCheck: (v: string) => `BDDK's Table 15 publishes ${v} for the same month.`,
    amounts: "Balance-sheet amounts, ₺ billion",
    amountRows: ["Non-performing loans, gross", "Stage 1 provisions", "Stage 2 provisions", "Stage 3 provisions", "Loans (Krediler)"],
    yearEarlier: "Year earlier", chgPct: "Change", bn: "bn",
    loansNote: "Loans here is the balance-sheet line Krediler. It is not the denominator of BDDK's NPL ratio, so the two amounts do not reproduce that ratio.",
    stgKicker: "Stages · audited quarterly statements",
    stgTitle: (v: string, q: string, y: string, up: boolean) => `Stage 2 loans were ${v} of gross loans in ${q}, ${up ? "up" : "down"} from ${y} a year earlier`,
    stgTitleLevel: (v: string, q: string) => `Stage 2 loans were ${v} of gross loans in ${q}`,
    stgDek: (n: number) => `Same ${n} banks in both quarters. Stage 2 is loans with a significant rise in credit risk that are still performing; Stage 3 is loans in default.`,
    stgChart: "Stage 2 and Stage 3, share of gross loans", quarterly: "quarterly", auditedSource: "Audited solo financial statements",
    s2: "Stage 2", s3: "Stage 3", gross: "Gross loans",
    stgCols: ["", "Loans, ₺bn", "Share of gross loans", "Provisions, ₺bn", "Coverage"],
    covOf: (k: number, n: number) => `${k} of ${n} banks`,
    stgCovNote: "Coverage uses only the banks that report both the loans and the provisions for that stage.",
    notBulletin: (n: number, c3: string, cb: string, m: string) => `Solo statements of ${n} audited banks, published quarterly. This is a different source and perimeter from the monthly bulletin above: Stage 3 coverage here (${c3}) is not comparable with the bulletin's ${cb} for ${m}, and this page does not reconcile the two.`,
    panelNote: (a: number, b: number) => (a === b ? "Takasbank and statements that fail Carthago's stage checks are left out." : `The number of banks in the sum rose from ${a} to ${b} over the period. Takasbank and statements that fail Carthago's stage checks are left out.`),
    banksIn: (n: number) => (n === 1 ? "1 bank" : `${n} banks`),
    sources: "Sources on this page",
    srcRows: [
      ["BDDK monthly bulletin", "Table 15, rows 1 and 2 (NPL ratio, coverage)"],
      ["BDDK monthly bulletin", "Table 1, items 10 to 15 (loans, NPLs, provisions by stage)"],
      ["Audited bank financials", "Solo statements, credit-quality stage tables"],
    ],
    next: "Continue",
    nextLinks: [["Compare banks on the NPL ratio", "/cross-bank?view=time&m=npl_ratio"], ["Stage 2 by bank, on each bank's page", "/banks"], ["Risk by loan type, NPL formation and the reference series", "#products"]],
    provSrcTitle: "Provisions by stage (balance sheet)", stgSrcTitle: "Loans and provisions by stage (audited)",
    provDef: "Expected-credit-loss provisions by stage and gross non-performing loans, from the sector balance sheet. Coverage = Stage 3 provisions ÷ gross NPLs.",
    stgDef: "Stage 2 and Stage 3 loans and their provisions from each bank's audited solo statements, summed. Share = stage loans ÷ gross loans of the same banks. Coverage = stage provisions ÷ stage loans, on banks that report both.",
    millionTL: "Million TL", thousandTL: "Thousand TL in the source; shown in ₺ billion",
    sectorBS: "All banks (BDDK sector aggregate, Table 1)",
    auditCov: (n: number) => `${n === 1 ? "1 bank's" : `${n} banks'`} solo statements; Takasbank and partitions failing the stage checks excluded`,
    stgTable: "Audited stage tables (unconsolidated, current period), summed across banks",
    bsTable: "BDDK monthly bulletin, Table 1 (balance sheet), items 10, 11, 13, 14, 15",
    openBank: "Bank statements", ratio: "Ratio", banks: "Banks",
    stgNum: "Stage 2 / Stage 3 loans (or their provisions)", stgDen: "Gross loans of the same banks (or that stage's loans)",
    metricNpl: "NPL ratio", metricCov: "Coverage", awaiting: "No audited quarter has ended by this month.",
  },
  tr: {
    crumb: ["Sektör", "Aktif kalitesi"],
    band: "Aktif kalitesi özeti",
    monthlySrc: "Aylık · BDDK bülteni", auditSrc: "Çeyreklik · denetlenmiş tablolar",
    stage2Share: "İkinci aşama payı", stage2Cov: "İkinci aşama karşılığı",
    provKicker: "Karşılıklar · aylık bülten",
    provTitleFlat: (v: string, y: string) => `Takipteki kredilerin karşılanma oranı ${v}; bir yıl öncesiyle hemen hemen aynı (${y})`,
    provTitleMove: (v: string, d: string, up: boolean) => `Takipteki kredilerin karşılanma oranı ${v}; bir yıl öncesine göre ${d} puan daha ${up ? "yüksek" : "düşük"}`,
    provTitleLevel: (v: string) => `Takipteki kredilerin karşılanma oranı ${v}`,
    provDek: (n: string, nUp: boolean, e: string, eUp: boolean) => `Bir yıl öncesine göre takipteki krediler ${n} ${nUp ? "arttı" : "azaldı"}, üçüncü aşama karşılıklar ${e} ${eUp ? "arttı" : "azaldı"}.`,
    covChart: "Takipteki kredilerin karşılanma oranı",
    atMonth: (m: string) => `${m} itibarıyla`,
    arith: ["Üçüncü aşama karşılıklar", "Brüt takipteki alacaklar", "Karşılık oranı"],
    arithCheck: (v: string) => `BDDK Tablo 15 aynı ay için ${v} yayımlıyor.`,
    amounts: "Bilanço tutarları, milyar ₺",
    amountRows: ["Brüt takipteki alacaklar", "Birinci aşama karşılıklar", "İkinci aşama karşılıklar", "Üçüncü aşama karşılıklar", "Krediler"],
    yearEarlier: "Bir yıl önce", chgPct: "Değişim", bn: "mlr",
    loansNote: "Buradaki krediler bilançodaki Krediler kalemidir. BDDK'nın takipteki kredi oranının paydası değildir; bu iki tutar o oranı vermez.",
    stgKicker: "Aşamalar · denetlenmiş çeyreklik tablolar",
    stgTitle: (v: string, q: string, y: string, up: boolean) => `İkinci aşama kredilerin brüt kredilere oranı ${q} itibarıyla ${v} oldu; bir yıl önceki ${y} düzeyinden ${up ? "yükseldi" : "geriledi"}`,
    stgTitleLevel: (v: string, q: string) => `İkinci aşama kredilerin brüt kredilere oranı ${q} itibarıyla ${v}`,
    stgDek: (n: number) => `İki çeyrekte de aynı ${n} banka. İkinci aşama, kredi riski önemli ölçüde artmış ama hâlâ ödenen kredilerdir; üçüncü aşama temerrütteki kredilerdir.`,
    stgChart: "İkinci ve üçüncü aşama, brüt kredilere oran", quarterly: "çeyreklik", auditedSource: "Denetlenmiş solo finansal tablolar",
    s2: "İkinci aşama", s3: "Üçüncü aşama", gross: "Brüt krediler",
    stgCols: ["", "Krediler, mlr ₺", "Brüt kredilere oran", "Karşılıklar, mlr ₺", "Karşılık oranı"],
    covOf: (k: number, n: number) => `${n} bankanın ${k}'${trPoss(k)}`,
    stgCovNote: "Karşılık oranı yalnızca o aşamanın kredilerini ve karşılıklarını birlikte açıklayan bankalarla hesaplanır.",
    notBulletin: (n: number, c3: string, cb: string, m: string) => `${n} denetlenmiş bankanın solo tabloları, çeyreklik. Yukarıdaki aylık bültenden farklı bir kaynak ve kapsam: buradaki üçüncü aşama karşılık oranı (${c3}) bültenin ${m} için yayımladığı ${cb} ile karşılaştırılamaz ve bu sayfa ikisini uzlaştırmaz.`,
    panelNote: (a: number, b: number) => (a === b ? "Takasbank ve Carthago'nun aşama kontrollerinden geçemeyen tablolar dışarıda bırakıldı." : `Toplama giren banka sayısı dönem boyunca ${a}'${trAbl(a)} ${b}'${trDat(b)} çıktı. Takasbank ve Carthago'nun aşama kontrollerinden geçemeyen tablolar dışarıda bırakıldı.`),
    banksIn: (n: number) => `${n} banka`,
    sources: "Bu sayfadaki kaynaklar",
    srcRows: [
      ["BDDK aylık bülten", "Tablo 15, satır 1 ve 2 (takipteki kredi oranı, karşılık oranı)"],
      ["BDDK aylık bülten", "Tablo 1, kalem 10–15 (krediler, takipteki alacaklar, aşamalara göre karşılıklar)"],
      ["Denetlenmiş banka finansalları", "Solo tablolar, kredi kalitesi aşama tabloları"],
    ],
    next: "Devam",
    nextLinks: [["Bankaları takipteki kredi oranında karşılaştır", "/cross-bank?view=time&m=npl_ratio"], ["Banka sayfalarında bankaya göre ikinci aşama", "/banks"], ["Kredi türüne göre risk, takibe giriş ve referans seriler", "#products"]],
    provSrcTitle: "Aşamalara göre karşılıklar (bilanço)", stgSrcTitle: "Aşamalara göre krediler ve karşılıklar (denetlenmiş)",
    provDef: "Sektör bilançosundan aşamalara göre beklenen zarar karşılıkları ve brüt takipteki alacaklar. Karşılık oranı = üçüncü aşama karşılıklar ÷ brüt takipteki alacaklar.",
    stgDef: "Her bankanın denetlenmiş solo tablolarından ikinci ve üçüncü aşama krediler ile karşılıkları, toplanmış. Oran = aşama kredileri ÷ aynı bankaların brüt kredileri. Karşılık oranı = aşama karşılıkları ÷ aşama kredileri; ikisini birlikte açıklayan bankalarla.",
    millionTL: "Milyon TL", thousandTL: "Kaynakta bin TL; milyar ₺ olarak gösterilir",
    sectorBS: "Tüm bankalar (BDDK sektör toplamı, Tablo 1)",
    auditCov: (n: number) => `${n} bankanın solo tabloları; Takasbank ve aşama kontrolünden geçemeyen dönemler hariç`,
    stgTable: "Denetlenmiş aşama tabloları (konsolide olmayan, cari dönem), bankalar toplamı",
    bsTable: "BDDK aylık bülten, Tablo 1 (bilanço), kalem 10, 11, 13, 14, 15",
    openBank: "Banka tabloları", ratio: "Oran", banks: "Banka",
    stgNum: "İkinci / üçüncü aşama krediler (ya da karşılıkları)", stgDen: "Aynı bankaların brüt kredileri (ya da o aşamanın kredileri)",
    metricNpl: "Takipteki kredi oranı", metricCov: "Karşılık oranı", awaiting: "Bu aya kadar sona eren denetlenmiş çeyrek yok.",
  },
};

const share = (a: number | null | undefined, b: number | null | undefined) => (a == null || !b ? null : (a / b) * 100);
const growth = (now: number | null | undefined, then: number | null | undefined) => (now == null || !then ? null : (now / then - 1) * 100);
const bn = (v: number | null | undefined, div: number, l: Locale) =>
  v == null ? "—" : (v / div).toLocaleString(l === "tr" ? "tr-TR" : "en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const dec = (v: number, dp: number, l: Locale) => Math.abs(v).toLocaleString(l === "tr" ? "tr-TR" : "en-US", { minimumFractionDigits: dp, maximumFractionDigits: dp });
const pctAbs = (v: number, l: Locale) => (l === "tr" ? `%${dec(v, 0, l)}` : `${dec(v, 0, l)}%`);
function pctChg(v: number | null, l: Locale) {
  if (v == null) return "—";
  const sg = signed(v, 1, l), sign = sg.charAt(0), body = sg.slice(1);
  return l === "tr" ? `${sign}%${body}` : `${sign}${body}%`;
}

export interface JourneyData {
  fs: FrontSeries;
  prov: ProvisionMonth[];
  stages: StageQuarter[];
}

export function parseJourney(raw: Record<string, string | string[] | undefined>, months: string[], latest: string) {
  const one = (k: string) => { const v = raw[k]; return Array.isArray(v) ? v[0] : v; };
  const requested = one("asof");
  const month = requested && months.includes(requested) ? requested : latest;
  const cmp: Compare = one("cmp") === "prev" ? "prev" : "yoy";
  const r = one("range");
  const range: "2y" | "3y" | "all" = r === "2y" || r === "all" ? r : "3y";
  const m: "npl" | "cov" = one("m") === "cov" ? "cov" : "npl";
  const g = one("g");
  const open = g && ["sector", "state", "domestic", "foreign", "participation", "devinv"].includes(g) ? (g as GroupId) : null;
  const srcRaw = one("src");
  const src = srcRaw && ["npl", "cov", "prov", "stg"].includes(srcRaw) ? srcRaw : null;
  const pinRaw = one("pin");
  const pin = pinRaw && /^\d{4}-\d{2}$/.test(pinRaw) && pinRaw < month && months.includes(pinRaw) ? pinRaw : null;
  const q: Query = {
    asof: month === latest ? undefined : month, cmp: cmp === "prev" ? "prev" : undefined, range: range === "3y" ? undefined : range,
    m: m === "npl" ? undefined : m, g: open ?? undefined, src: src ?? undefined, pin: pin ?? undefined,
  };
  return { month, cmp, range, m, open, src, pin, q };
}

export function Journey({ data, l, view, latest }: { data: JourneyData; l: Locale; view: ReturnType<typeof parseJourney>; latest: string }) {
  const { fs, prov, stages } = data;
  const { month, cmp, range, m, open, src, pin, q } = view;
  const t = UI[l], w = W[l];
  const aNpl = analyseAt(fs, "npl", month, cmp);
  const aCov = analyseAt(fs, "cov", month, cmp);
  const aMoved = analyseAt(fs, m, pin ?? month, cmp);
  const focus = pin ?? month;
  const asof = q.asof ?? null;

  // audited quarters visible at the view month, and the one the focus month can see
  const qs = stages.filter((r) => quarterEnd(r.period) <= month);
  const qLast = qs.at(-1) ?? null;
  const qYear = qLast ? qs.find((r) => r.period === `${Number(qLast.period.slice(0, 4)) - 1}${qLast.period.slice(4)}`) ?? null : null;
  const fq = pin ? qs.filter((r) => r.period <= quarterEndingBy(pin)).at(-1) ?? qs[0] ?? null : qLast;

  // ── band ──
  const s2now = qLast ? share(qLast.s2, qLast.tot) : null;
  const s2yoy = qLast && qYear && qLast.nm >= 5 ? (share(qLast.s2m, qLast.totm) ?? 0) - (share(qLast.s2mp, qLast.totmp) ?? 0) : null;
  const c2now = qLast ? share(qLast.e2, qLast.s2e) : null, c2y = qYear ? share(qYear.e2, qYear.s2e) : null;
  const c2same = !!(qLast && qYear && qYear.n2e === qLast.n2e);
  const chg = (v: number | null, dp: number) => (v == null ? "" : `${pp(v, dp, l)} ${t.yoyS}`);
  const band: BandItem[] = [
    { key: "npl", label: MEASURES.npl.metric[l], value: aNpl.last ? pct(aNpl.last.value, 2, l) : "—", change: chg(aNpl.yoy, 2), date: aNpl.last ? monthShort(aNpl.last.period, l) : "", source: w.monthlySrc, href: `${hrefWith(PATH, q, { m: undefined, g: undefined })}#who-moved`, current: m === "npl" },
    { key: "cov", label: MEASURES.cov.label[l], value: aCov.last ? pct(aCov.last.value, 1, l) : "—", change: chg(aCov.yoy, 1), date: aCov.last ? monthShort(aCov.last.period, l) : "", source: w.monthlySrc, href: `${hrefWith(PATH, q, { m: "cov", g: undefined })}#who-moved`, current: m === "cov" },
    { key: "s2", label: w.stage2Share, value: pct(s2now, 1, l), change: chg(s2yoy, 1), date: qLast ? quarterShort(qLast.period, l) : "", source: w.auditSrc, href: "#stages" },
    { key: "c2", label: w.stage2Cov, value: pct(c2now, 1, l), change: c2same && c2now != null && c2y != null ? chg(c2now - c2y, 1) : qLast ? w.covOf(qLast.n2e, qLast.n) : "", date: qLast ? quarterShort(qLast.period, l) : "", source: w.auditSrc, href: "#stages" },
  ];

  const metricSwitch = [
    { id: "npl", label: w.metricNpl, current: m === "npl", href: hrefWith(PATH, q, { m: undefined, g: undefined }) },
    { id: "cov", label: w.metricCov, current: m === "cov", href: hrefWith(PATH, q, { m: "cov", g: undefined }) },
  ];

  const spec: DrawerSpec | null = src === "prov" ? provSpec(prov, month, pin, l, asof)
    : src === "stg" ? stgSpec(qs, fq, l, asof)
    : src === "npl" ? measureSpec(aNpl, l, asof)
    : src === "cov" ? measureSpec(aCov, l, asof) : null;

  return <>
    <Dateline path={PATH} q={q} months={fs.months} month={month} latest={latest} l={l} pin={pin}
      crumbs={[{ href: asof ? `/?asof=${asof}` : "/", label: w.crumb[0] }, { label: w.crumb[1] }]} />
    <Lead a={aNpl} l={l} path={PATH} q={q} range={range} pin={pin} pinnable
      links={<>
        <SourceLink href={hrefWith(PATH, q, { src: "npl" })} l={l} />
        <Link href="/cross-bank?view=time&m=npl_ratio">{w.nextLinks[0][0]}</Link>
      </>} />
    <Band items={band} label={w.band} />
    <WhoMoved a={aMoved} l={l} path={PATH} q={q} open={open} metricSwitch={metricSwitch} />
    <Provisions aCov={aCov} prov={prov} fs={fs} month={month} focus={focus} pin={pin} l={l} q={q} range={range} />
    {qLast && fq ? <Stages qs={qs} q0={qLast} qYear={qYear} fq={fq} fs={fs} pin={pin} l={l} q={q} />
      : <section className={s.sx} id="stages"><header className={s.sxHead}><p className={s.sxKicker}>{w.stgKicker}</p><p className={s.sxDek}>{w.awaiting}</p></header></section>}
    <section className={`${s.grid12} ${s.sources}`} aria-label={w.sources}>
      <div className={s.srcCol}>
        <h2 className={s.secTitle}>{w.sources}</h2>
        <ul className={s.list}>{w.srcRows.map((r, i) => <li key={i} className={s.rl}>
          <span className={s.rlD}>{i < 2 ? monthShort(month, l) : qLast ? quarterShort(qLast.period, l) : "—"}</span>
          {i < 2 ? <a className={s.rlK} href="https://www.bddk.org.tr/BultenAylik" rel="noopener">{r[0]}</a> : <Link className={s.rlK} href="/banks">{r[0]}</Link>}
          <span className={s.rlS}>{[r[1], i === 2 && qLast ? w.banksIn(qLast.n) : ""].filter(Boolean).join(" · ")}</span>
        </li>)}</ul>
      </div>
      <div className={s.nextCol}>
        <h2 className={s.secTitle}>{w.next}</h2>
        <ul className={s.list}>{w.nextLinks.map(([label, href]) => <li key={href} className={s.next}>
          <Link href={href.startsWith("#") || href.startsWith("/cross-bank") ? href : `${href}${asof ? `${href.includes("?") ? "&" : "?"}asof=${asof}` : ""}`}>{label}<span aria-hidden="true"> →</span></Link>
        </li>)}</ul>
      </div>
    </section>
    <SourceDrawer spec={spec} closeHref={hrefWith(PATH, q, { src: undefined })} l={l} />
  </>;
}

// ───────────────────────────────────────────── provisions ──
function Provisions({ aCov, prov, fs, month, focus, pin, l, q, range }: {
  aCov: Analysis; prov: ProvisionMonth[]; fs: FrontSeries; month: string; focus: string; pin: string | null; l: Locale; q: Query; range: "2y" | "3y" | "all";
}) {
  const t = UI[l], w = W[l];
  if (aCov.empty || !aCov.last) return null;
  const covNow = aCov.last.value as number, covY = aCov.year?.value ?? null;
  const title = covY == null ? w.provTitleLevel(pct(covNow, 1, l))
    : Math.abs(covNow - covY) < 0.5 ? w.provTitleFlat(pct(covNow, 1, l), pct(covY, 1, l))
    : w.provTitleMove(pct(covNow, 1, l), dec(covNow - covY, 1, l), covNow > covY);
  const byP = new Map(prov.map((r) => [r.period, r]));
  const yearBack = (p: string) => `${Number(p.slice(0, 4)) - 1}${p.slice(4)}`;
  const v = byP.get(month), vy = byP.get(yearBack(month));
  const gN = growth(v?.npl, vy?.npl), gE = growth(v?.ecl3, vy?.ecl3);
  const f = byP.get(focus), fy = byP.get(yearBack(focus));
  const covSeries = (fs.by.cov?.sector ?? []).filter((r) => r.value != null && r.period <= month);
  const covAtFocus = covSeries.find((r) => r.period === focus)?.value ?? null;
  const n = range === "all" ? covSeries.length : range === "2y" ? 25 : 37;
  let from = Math.max(0, covSeries.length - n);
  const pinIdx = pin ? covSeries.findIndex((r) => r.period === pin) : -1;
  if (pinIdx >= 0 && pinIdx < from) from = Math.max(0, pinIdx - 2);
  const pts: Pt[] = covSeries.slice(from);
  const rowsK = ["npl", "ecl1", "ecl2", "ecl3", "loans"] as const;
  const bnU = "₺";
  return <section className={s.sx} id="provisions" aria-labelledby="provisions-title">
    <header className={s.sxHead}>
      <p className={s.sxKicker}>{w.provKicker}</p>
      <h2 className={s.sxTitle} id="provisions-title">{title}</h2>
      {gN != null && gE != null && <p className={s.sxDek}>{w.provDek(pctAbs(gN, l), gN >= 0, pctAbs(gE, l), gE >= 0)}</p>}
    </header>
    <div className={`${s.sxGrid} ${s.grid12}`}>
      <div className={s.sxMain}>
        <FrontChart series={[{ id: "cov", pts, kind: "hero" }]} freq="M" dp={1} locale={l}
          title={w.covChart} freqLabel={t.monthly} source={MEASURES.cov.table[l]} height={250} compactHeight={190}
          pin={pinIdx >= 0 ? pin : null} pinBase={{ path: PATH, query: queryWithout(q, "pin") }}
          pinnedLabel={t.pinned} pinHint={t.pinHint} />
      </div>
      <div className={s.sxSide}>
        {f && f.npl && f.ecl3 != null ? <div className={s.arith}>
          <p className={s.arK}>{w.atMonth(monthLong(focus, l))}</p>
          <div className={s.arRow}><span>{w.arith[0]}</span><b>{bnU}{bn(f.ecl3, 1000, l)} {w.bn}</b></div>
          <div className={s.arRow}><span><span className={s.arSym} aria-hidden="true">÷</span>{w.arith[1]}</span><b>{bnU}{bn(f.npl, 1000, l)} {w.bn}</b></div>
          <div className={`${s.arRow} ${s.arEq}`}><span><span className={s.arSym} aria-hidden="true">=</span>{w.arith[2]}</span><b>{pct((f.ecl3 / f.npl) * 100, 1, l)}</b></div>
          {covAtFocus != null && <p className={s.arCheck}>{w.arithCheck(pct(covAtFocus, 2, l))}</p>}
        </div> : null}
        {f && <div className={s.sxScroll}><table className={s.sxTable}>
          <caption>{w.amounts}</caption>
          <thead><tr><th scope="col" /><th scope="col">{monthShort(focus, l)}</th><th scope="col">{fy ? monthShort(fy.period, l) : w.yearEarlier}</th><th scope="col">{w.chgPct}</th></tr></thead>
          <tbody>{rowsK.map((k, i) => <tr key={k} data-ref={k === "loans" ? "true" : undefined}>
            <th scope="row">{w.amountRows[i]}</th>
            <td>{bn(f[k], 1000, l)}</td><td>{fy ? bn(fy[k], 1000, l) : "—"}</td><td>{fy ? pctChg(growth(f[k], fy[k]), l) : "—"}</td>
          </tr>)}</tbody>
        </table></div>}
        <p className={s.sxNote}>{w.loansNote}</p>
        <div className={s.sxLinks}>
          <SourceLink href={hrefWith(PATH, q, { src: "prov" })} l={l} />
          <Link href={hrefWith(PATH, q, { src: "cov" })} scroll={false} aria-haspopup="dialog">{MEASURES.cov.label[l]}</Link>
        </div>
      </div>
    </div>
  </section>;
}

// ───────────────────────────────────────────── audited stages ──
function Stages({ qs, q0, qYear, fq, fs, pin, l, q }: {
  qs: StageQuarter[]; q0: StageQuarter; qYear: StageQuarter | null; fq: StageQuarter; fs: FrontSeries; pin: string | null; l: Locale; q: Query;
}) {
  const t = UI[l], w = W[l];
  const matched = !!qYear && q0.nm >= 5;
  const nowM = matched ? share(q0.s2m, q0.totm) : null, yM = matched ? share(q0.s2mp, q0.totmp) : null;
  const title = nowM != null && yM != null
    ? w.stgTitle(pct(nowM, 1, l), quarterLong(q0.period, l), pct(yM, 1, l), nowM > yM)
    : w.stgTitleLevel(pct(share(q0.s2, q0.tot), 1, l), quarterLong(q0.period, l));
  const s2: Pt[] = qs.map((r) => ({ period: r.period, value: share(r.s2, r.tot) }));
  const s3: Pt[] = qs.map((r) => ({ period: r.period, value: share(r.s3, r.tot3) }));
  const c2 = share(fq.e2, fq.s2e), c3 = share(fq.e3, fq.s3e);
  const bulletinCov = (fs.by.cov?.sector ?? []).find((r) => r.period === quarterEnd(fq.period))?.value ?? null;
  const cell = (v: ReactNode, sub?: ReactNode) => <td>{v}{sub && <span className={s.sub}>{sub}</span>}</td>;
  return <section className={s.sx} id="stages" aria-labelledby="stages-title">
    <header className={s.sxHead}>
      <p className={s.sxKicker}>{w.stgKicker}</p>
      <h2 className={s.sxTitle} id="stages-title">{title}</h2>
      {matched && <p className={s.sxDek}>{w.stgDek(q0.nm)}</p>}
    </header>
    {c3 != null && bulletinCov != null && <p className={s.sxBasis}>{w.notBulletin(fq.n, pct(c3, 1, l), pct(bulletinCov, 1, l), monthLong(quarterEnd(fq.period), l))}</p>}
    <div className={`${s.sxGrid} ${s.grid12}`}>
      <div className={s.sxMain}>
        <FrontChart series={[{ id: "s2", pts: s2, kind: "hero", label: w.s2 }, { id: "s3", pts: s3, kind: "ink", label: w.s3 }]}
          freq="Q" dp={1} locale={l} title={w.stgChart} freqLabel={w.quarterly} source={w.auditedSource}
          height={250} compactHeight={200} zeroBase endLabels="side"
          pin={pin ? fq.period : null}
          pinBase={{ path: PATH, query: queryWithout(q, "pin"), quarterEnd: true }}
          pinnedLabel={t.pinned} extraByIndex={qs.map((r) => w.banksIn(r.n))} />
      </div>
      <div className={s.sxSide}>
        <div className={s.sxScroll}><table className={s.sxTable}>
          <caption>{w.atMonth(quarterLong(fq.period, l))} · {w.banksIn(fq.n)}</caption>
          <thead><tr>{w.stgCols.map((c, i) => <th key={i} scope="col">{c}</th>)}</tr></thead>
          <tbody>
            <tr><th scope="row">{w.s2}</th>{cell(bn(fq.s2, 1e6, l))}{cell(pct(share(fq.s2, fq.tot), 1, l))}{cell(bn(fq.e2, 1e6, l))}{cell(pct(c2, 1, l), fq.n2e < fq.n ? w.covOf(fq.n2e, fq.n) : null)}</tr>
            <tr><th scope="row">{w.s3}</th>{cell(bn(fq.s3, 1e6, l))}{cell(pct(share(fq.s3, fq.tot3), 1, l))}{cell(bn(fq.e3, 1e6, l))}{cell(pct(c3, 1, l), fq.n3e < fq.n ? w.covOf(fq.n3e, fq.n) : null)}</tr>
            <tr data-ref="true"><th scope="row">{w.gross}</th>{cell(bn(fq.tot, 1e6, l))}<td /><td /><td /></tr>
          </tbody>
        </table></div>
        <p className={s.sxNote}>{w.stgCovNote} {w.panelNote(qs[0].n, q0.n)}</p>
        <div className={s.sxLinks}><SourceLink href={hrefWith(PATH, q, { src: "stg" })} l={l} /></div>
      </div>
    </div>
  </section>;
}

// ───────────────────────────────────────────── drawers ──
function provSpec(prov: ProvisionMonth[], month: string, pin: string | null, l: Locale, asof: string | null): DrawerSpec | null {
  const t = UI[l], w = W[l], m = MEASURES.cov;
  const rows = prov.filter((r) => r.period <= month);
  if (!rows.length) return null;
  return {
    title: w.provSrcTitle,
    dl: [
      [t.definition, w.provDef], [t.unit, w.millionTL], [t.numerator, m.num[l]], [t.denominator, m.den[l]],
      m.deriv ? [t.derivation, m.deriv[l]] : null, [t.period, monthLong(pin ?? month, l)], [t.coverage, w.sectorBS], [t.sourceTable, w.bsTable],
      [t.original, <a key="o" href="https://www.bddk.org.tr/BultenAylik" rel="noopener">www.bddk.org.tr/BultenAylik</a>],
    ],
    head: [t.period, w.amountRows[0], w.amountRows[1], w.amountRows[2], w.amountRows[3], w.ratio],
    rows: rows.slice(-13).reverse().map((r) => [monthShort(r.period, l), bn(r.npl, 1000, l), bn(r.ecl1, 1000, l), bn(r.ecl2, 1000, l), bn(r.ecl3, 1000, l), pct(share(r.ecl3, r.npl), 1, l)]),
    csvName: `carthago-provisions-by-stage-sector${asof ? `-asof-${asof}` : ""}.csv`,
    csv: ["period,npl_gross_mn_tl,ecl_stage1_mn_tl,ecl_stage2_mn_tl,ecl_stage3_mn_tl,loans_krediler_mn_tl",
      ...rows.map((r) => [r.period, r.npl, r.ecl1, r.ecl2, r.ecl3, r.loans].map((x) => x ?? "").join(","))].join("\n"),
  };
}

function stgSpec(qs: StageQuarter[], fq: StageQuarter | null, l: Locale, asof: string | null): DrawerSpec | null {
  const t = UI[l], w = W[l];
  const q0 = qs.at(-1);
  if (!q0 || !fq) return null;
  return {
    title: w.stgSrcTitle,
    dl: [
      [t.definition, w.stgDef], [t.unit, w.thousandTL], [t.numerator, w.stgNum], [t.denominator, w.stgDen],
      [t.period, quarterLong(fq.period, l)], [t.coverage, w.auditCov(q0.n)], [t.sourceTable, w.stgTable],
      [t.original, <Link key="o" href="/banks">{w.openBank}</Link>],
    ],
    head: [t.period, w.s2, w.s3, w.banks],
    rows: qs.slice().reverse().map((r) => [quarterShort(r.period, l), pct(share(r.s2, r.tot), 1, l), pct(share(r.s3, r.tot3), 1, l), String(r.n)]),
    csvName: `carthago-stages-audited${asof ? `-asof-${asof}` : ""}.csv`,
    csv: ["period,banks,stage2_th_tl,stage3_th_tl,gross_loans_th_tl,stage2_cov_loans_th_tl,stage2_ecl_th_tl,stage2_cov_banks,stage3_cov_loans_th_tl,stage3_ecl_th_tl,stage3_cov_banks",
      ...qs.map((r) => [r.period, r.n, r.s2, r.s3, r.tot, r.s2e, r.e2, r.n2e, r.s3e, r.e3, r.n3e].map((x) => x ?? "").join(","))].join("\n"),
  };
}
