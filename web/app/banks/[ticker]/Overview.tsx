/**
 * The bank page's Overview (2026-12-20 redesign; mockup approved by Salim).
 *
 *   1. The lead: a computed headline on the metric with the strongest story
 *      (lib/bank-overview.ts `pickHero`), the figure, and the bank's line on
 *      its peers' middle half and median.
 *   2. "Among peers": every headline metric on ONE peer basis — value, path,
 *      change, the whole field as dots, rank. A row switches the lead (?m=).
 *   3. "How the profit is made": last-12-month P&L per ₺100 of average assets
 *      against the per-line peer median, down to ROA → leverage → ROE → real
 *      ROE, and the same cut quarter by quarter.
 *   4. "Balance sheet, funding and loan quality": the mix of both sides against
 *      the median, the loan stages with their coverage, coverage over time.
 *
 * Every sentence is computed from the numbers it sits beside; a block whose
 * inputs do not resolve is left out. Text is EN/TR inline (the front-frame
 * pattern, lib/findings.ts) because the Turkish sentences need case suffixes
 * on the computed figures.
 */
import Link from "next/link";
import type { ReactNode } from "react";
import { FrontChart } from "@/app/components/front/FrontChart";
import { pct, pp, quarterShort, signed, signedPct, trPoss, type Locale } from "@/app/lib/findings";
import {
  ASSET_PARTS,
  LIAB_PARTS,
  PROFIT_LINES,
  type BalanceMix,
  type HeroPick,
  type NiiBridge,
  type NiiStep,
  type MixPart,
  type PeerRow,
  type PeerUniverse,
  type ProfitLine,
  type ProfitStructure,
  type QuarterSlice,
  type StageRow,
} from "@/app/lib/bank-overview";
import type { MetricKey } from "@/app/lib/heatmap";
import { realRate } from "@/app/lib/real-terms";
import { nf } from "@/app/lib/chart-format";

type L2 = Record<Locale, string>;
const t2 = (en: string, tr: string): L2 => ({ en, tr });

const MET: Partial<Record<MetricKey, { name: L2; def: L2 }>> = {
  total_assets: { name: t2("Total assets", "Toplam aktifler"), def: t2("Balance-sheet size", "Bilanço büyüklüğü") },
  car: { name: t2("Capital adequacy", "Sermaye yeterliliği"), def: t2("Total own funds ÷ risk-weighted assets", "Toplam özkaynak ÷ risk ağırlıklı varlıklar") },
  cet1: { name: t2("CET1 ratio", "Çekirdek sermaye oranı"), def: t2("Common equity tier 1 ÷ risk-weighted assets", "Ana sermaye (CET1) ÷ risk ağırlıklı varlıklar") },
  npl_ratio: { name: t2("NPL ratio", "Takipteki kredi oranı"), def: t2("Stage 3 loans ÷ gross loans", "Üçüncü aşama ÷ brüt krediler") },
  npl_coverage: { name: t2("NPL coverage", "Karşılık oranı"), def: t2("Stage 3 provisions ÷ non-performing loans", "Üçüncü aşama karşılığı ÷ takipteki krediler") },
  roe: { name: t2("Return on equity", "Özkaynak kârlılığı"), def: t2("Last 12 months' net profit ÷ average equity", "Son 12 ay net kâr ÷ ortalama özkaynak") },
  nim: { name: t2("Net interest margin", "Net faiz marjı"), def: t2("Last 12 months' net interest ÷ average interest-earning assets", "Son 12 ay net faiz ÷ ortalama faiz getiren aktifler") },
  cost_income: { name: t2("Cost / income", "Gider / gelir"), def: t2("Last 12 months' operating expenses ÷ income; lower is better", "Son 12 ay faaliyet giderleri ÷ gelirler; düşük olan iyi") },
  lcr: { name: t2("Liquidity coverage", "Likidite karşılama oranı"), def: t2("High-quality liquid assets ÷ 30-day net outflows", "Yüksek kaliteli likit varlık ÷ 30 günlük net çıkış") },
};
const GROUP: Record<PeerRow["spec"]["group"], L2> = {
  scale: t2("Scale", "Ölçek"),
  capital: t2("Capital", "Sermaye"),
  quality: t2("Asset quality", "Aktif kalitesi"),
  returns: t2("Profitability", "Kârlılık"),
  liquidity: t2("Liquidity", "Likidite"),
};
/** "23 deposit banks" / "23 mevduat bankası" (Turkish keeps the noun singular after a numeral). */
const UNI_N: Record<PeerUniverse, L2> = {
  deposit: t2("deposit banks", "mevduat bankası"),
  participation: t2("participation banks", "katılım bankası"),
  devinv: t2("development & investment banks", "kalkınma ve yatırım bankası"),
  all: t2("banks", "banka"),
};
const UNI_PL: Record<PeerUniverse, L2> = {
  deposit: t2("Deposit banks", "Mevduat bankaları"),
  participation: t2("Participation banks", "Katılım bankaları"),
  devinv: t2("Development & investment banks", "Kalkınma ve yatırım bankaları"),
  all: t2("All banks", "Tüm bankalar"),
};
const UNI_LOC: Record<PeerUniverse, string> = {
  deposit: "mevduat bankalarında",
  participation: "katılım bankalarında",
  devinv: "kalkınma ve yatırım bankalarında",
  all: "tüm bankalarda",
};
const uniCount = (n: number, u: PeerUniverse, l: Locale) => `${n} ${UNI_N[u][l]}`;
/** "The deposit-bank median" / "Mevduat bankalarının medyanı". */
const MEDIAN_OF: Record<PeerUniverse, L2> = {
  deposit: t2("the deposit-bank median", "mevduat bankalarının medyanı"),
  participation: t2("the participation-bank median", "katılım bankalarının medyanı"),
  devinv: t2("the development & investment bank median", "kalkınma ve yatırım bankalarının medyanı"),
  all: t2("the median across all banks", "tüm bankaların medyanı"),
};
const cap = (s: string) => s.charAt(0).toLocaleUpperCase("tr") + s.slice(1);
const lc = (s: string, l: Locale) => s.charAt(0).toLocaleLowerCase(l === "tr" ? "tr" : "en") + s.slice(1);
const num = (v: number, dp: number, l: Locale) => nf(Math.abs(v), dp, l === "tr" ? "tr-TR" : "en-US");
/** ₺ per 100 of assets: "₺5.13", "−₺1.11". */
const tl = (v: number, l: Locale, dp = 2) => `${Number(v.toFixed(dp)) < 0 ? "−" : ""}₺${num(v, dp, l)}`;
const tlSigned = (v: number, l: Locale, dp = 2, lira = false) => {
  const r = Number(v.toFixed(dp));
  return `${r > 0 ? "+" : r < 0 ? "−" : "±"}${lira ? "₺" : ""}${num(v, dp, l)}`;
};
/** Thousand-TL amounts → "₺10.12 trn" / "₺311.5 bn". */
const money = (thousands: number, l: Locale) =>
  thousands >= 1e9
    ? `₺${num(thousands / 1e9, 2, l)} ${l === "tr" ? "trilyon" : "trn"}`
    : `₺${num(thousands / 1e6, thousands >= 1e8 ? 0 : 1, l)} ${l === "tr" ? "milyar" : "bn"}`;
const fmtMetric = (r: PeerRow, v: number, l: Locale) => (r.spec.key === "total_assets" ? money(v, l) : pct(v, r.spec.dec, l));
const fmtChange = (r: PeerRow, v: number | null, l: Locale) =>
  v == null ? "—" : r.spec.change === "growth" ? signedPct(v, 1, l) : pp(v, r.spec.dec, l);
const rankText = (rank: number, n: number, l: Locale) => (l === "tr" ? `${n} içinde ${rank}.` : `${rank} of ${n}`);

// ───────────────────────────────────────────────────────────── shared ──

function SectionHead({ title, meta }: { title: string; meta?: string }) {
  return (
    <div className="mt-12 flex flex-col gap-0.5 border-t-2 border-foreground pt-3 md:flex-row md:items-baseline md:justify-between md:gap-5">
      <h2 className="text-[22px] font-semibold tracking-[-0.015em] text-foreground md:text-[24px]">{title}</h2>
      {meta && <span className="text-[13px] text-faint">{meta}</span>}
    </div>
  );
}
const Cap = ({ title, note }: { title: string; note?: string }) => (
  <div className="mb-1.5 text-[14px] font-semibold text-foreground">
    {title}
    {note && <span className="ml-1.5 font-normal text-faint">{note}</span>}
  </div>
);
const Note = ({ children }: { children: ReactNode }) => <p className="mt-2 text-[13px] leading-relaxed text-faint">{children}</p>;
const Swatch = ({ color, round }: { color: string; round?: boolean }) => (
  <i aria-hidden className="mr-1.5 inline-block h-2.5 w-2.5 align-[-1px]" style={{ background: color, borderRadius: round ? 999 : 2 }} />
);

function Spark({ values, w = 104, h = 26 }: { values: (number | null)[]; w?: number; h?: number }) {
  const v = values.filter((x): x is number => x != null);
  if (v.length < 2) return null;
  const mn = Math.min(...v);
  const r = Math.max(...v) - mn || 1;
  const pts = values.map((x, i) => (x == null ? null : [(i / (values.length - 1)) * (w - 6) + 2, h - 3 - ((x - mn) / r) * (h - 8)] as const));
  const d = pts.map((p, i) => (p ? `${i && pts[i - 1] ? "L" : "M"}${p[0].toFixed(1)} ${p[1].toFixed(1)}` : "")).join("");
  const last = pts[pts.length - 1];
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} aria-hidden className="ml-auto block">
      <path d={d} fill="none" stroke="var(--data)" strokeWidth={1.5} />
      {last && <circle cx={last[0]} cy={last[1]} r={2.5} fill="var(--data)" />}
    </svg>
  );
}

/** The field as dots: middle half shaded, median tick, the bank as the big dot. */
function Strip({ row, w }: { row: PeerRow; w: number }) {
  const { lo, hi, log, threshold } = row.spec;
  const f = (v: number) => (log ? Math.log10(Math.max(v, 1)) : v);
  const x = (v: number) => 6 + ((Math.min(Math.max(f(v), f(lo)), f(hi)) - f(lo)) / (f(hi) - f(lo))) * (w - 12);
  return (
    <svg width={w} height={26} viewBox={`0 0 ${w} 26`} aria-hidden className="block">
      <line x1={6} x2={w - 6} y1={13} y2={13} stroke="var(--hair)" strokeWidth={2} />
      <rect x={x(row.q1)} y={6} width={Math.max(2, x(row.q3) - x(row.q1))} height={14} fill="color-mix(in srgb, var(--context) 28%, transparent)" />
      {threshold != null && <line x1={x(threshold)} x2={x(threshold)} y1={2} y2={24} stroke="var(--warning)" strokeWidth={1.5} strokeDasharray="3 2" />}
      {row.field.filter((p) => p.value !== row.value).map((p, i) => <circle key={i} cx={x(p.value)} cy={13} r={2.6} fill="var(--context)" />)}
      <line x1={x(row.median)} x2={x(row.median)} y1={3} y2={23} stroke="var(--foreground)" strokeWidth={2} />
      <circle cx={x(row.value)} cy={13} r={5.5} fill="var(--data)" stroke="var(--card)" strokeWidth={1.5} />
    </svg>
  );
}

// ─────────────────────────────────────────────────────────────── lead ──

export function OverviewLead({ hero, bank, l, compareHref }: { hero: HeroPick; bank: string; l: Locale; compareHref: string }) {
  const r = hero.row;
  const m = MET[r.spec.key];
  if (!m) return null;
  const name = m.name[l];
  const up = r.spec.higherIsBetter ? hero.kind === "better_streak" : hero.kind === "worse_streak";
  const aboveMed = r.value > r.median;
  const favourable = r.spec.higherIsBetter ? aboveMed : !aboveMed;
  const side = l === "tr" ? (aboveMed ? "üstünde" : "altında") : aboveMed ? "above" : "below";
  const highest = (hero.kind === "worst") !== r.spec.higherIsBetter;
  let headline: string;
  if (hero.kind === "worse_streak" || hero.kind === "better_streak") {
    const move = l === "tr" ? `${name} ${hero.streak} çeyrektir ${up ? "yükseliyor" : "düşüyor"}` : `${name} has ${up ? "risen" : "fallen"} for ${hero.streak} quarters in a row`;
    const pos =
      hero.kind === "better_streak"
        ? l === "tr" ? `emsal medyanın ${side}` : `${side} the peer median`
        : favourable
          ? l === "tr" ? `hâlâ emsal medyanın ${side}` : `still ${side} the peer median`
          : l === "tr" ? `emsal medyanın da ${side}` : `and is ${side} the peer median`;
    headline = `${move}; ${pos}`;
  } else if (hero.kind === "worst" || hero.kind === "best") {
    headline = l === "tr"
      ? `${name} ${uniCount(r.n, r.universe, l)} arasında en ${highest ? "yüksek" : "düşük"}`
      : `${name}: the ${highest ? "highest" : "lowest"} of ${uniCount(r.n, r.universe, l)}`;
  } else {
    headline = l === "tr"
      ? `${name} emsal medyanın ${side}: ${rankText(r.rank, r.n, l)} sırada`
      : `${name} ${side} the peer median: ${rankText(r.rank, r.n, l)}`;
  }
  const lower = r.field.filter((p) => p.value < r.value).length;
  const last = r.series[r.series.length - 1];
  const ago = r.series[r.series.length - 5];
  const k = hero.streak;
  const streakBase = k >= 2 ? r.series[r.series.length - 1 - k]?.period ?? null : null;
  const unit = l === "tr" ? "çeyrek üst üste" : "quarters in a row";
  const streakLabel = streakBase
    ? l === "tr"
      ? `${k} ${unit} ${up ? "artış" : "düşüş"} · ${quarterShort(streakBase, l)} sonrası`
      : `${k} ${unit} ${up ? "up" : "down"} · since ${quarterShort(streakBase, l)}`
    : undefined;
  return (
    <section className="mt-8 grid gap-8 pb-4 lg:grid-cols-[minmax(0,500px)_minmax(0,1fr)] lg:gap-14">
      <div>
        <div className="text-[14px] font-medium text-muted-foreground">
          {GROUP[r.spec.group][l]} · {l === "tr" ? `${uniCount(r.n, r.universe, l)} arasında` : `among ${uniCount(r.n, r.universe, l)}`}
        </div>
        <h2 className="mb-5 mt-3 text-[30px] font-semibold leading-[1.1] tracking-[-0.025em] text-foreground md:text-[40px]">{headline}</h2>
        <div className="flex items-start gap-5 border-t border-border pt-4">
          <div className="text-[40px] font-semibold leading-none tracking-[-0.02em] tabular-nums text-foreground md:text-[50px]">{fmtMetric(r, r.value, l)}</div>
          <div className="text-[14px] leading-[1.75] text-muted-foreground">
            <b className="font-semibold text-foreground">{fmtChange(r, r.qoq, l)}</b> {l === "tr" ? "çeyreklik" : "on the quarter"}
            {"  "}
            <b className="ml-3 font-semibold text-foreground">{fmtChange(r, r.yoy, l)}</b> {l === "tr" ? "yıllık" : "on the year"}
            <br />
            <span className="mr-1.5 inline-block h-2 w-2 rounded-full bg-[var(--data)]" />
            {quarterShort(last.period, l)}
            {ago?.value != null && (
              <>
                <span className="ml-4 mr-1.5 inline-block h-2 w-2 rounded-full border-[1.5px] border-[var(--data)]" />
                {quarterShort(ago.period, l)} {fmtMetric(r, ago.value, l)}
              </>
            )}
          </div>
        </div>
        <p className="mt-4 max-w-[60ch] text-[15px] leading-relaxed text-foreground">
          {l === "tr"
            ? `${cap(MEDIAN_OF[r.universe].tr)} ${fmtMetric(r, r.median, l)}; ${lower} bankanın değeri daha düşük. `
            : `${cap(MEDIAN_OF[r.universe].en)} is ${fmtMetric(r, r.median, l)}; ${lower} ${lower === 1 ? "bank is" : "banks are"} lower. `}
          <span className="text-muted-foreground">{m.def[l]}.</span>
        </p>
        <div className="mt-4 text-[14px] font-medium">
          <Link href={compareHref} className="text-[var(--data)]">
            {l === "tr" ? "Bu göstergede bankaları karşılaştır" : "Compare banks on this measure"} →
          </Link>
        </div>
      </div>
      <div>
        <FrontChart
          series={[{ id: "bank", pts: r.series, kind: "hero", label: bank }]}
          freq="Q"
          dp={r.spec.dec}
          locale={l}
          title={name}
          freqLabel={l === "tr" ? "çeyreklik · denetimli" : "quarterly · audited"}
          source={l === "tr" ? "Denetimli çeyreklik raporlar" : "Audited quarterly filings"}
          height={300}
          compactHeight={240}
          yearAgo={ago?.value != null ? ago.period : null}
          streakBase={streakBase}
          streakLabel={streakLabel}
          reference={{ pts: r.bands.map((b) => ({ period: b.period, value: b.mid })), label: l === "tr" ? "Medyan" : "Median" }}
          band={r.bands}
          endLabels="dot"
        />
        <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-[13px] text-muted-foreground">
          <span><i aria-hidden className="mr-1.5 inline-block h-0.5 w-4 align-middle bg-[var(--data)]" />{bank}</span>
          <span><i aria-hidden className="mr-1.5 inline-block h-2.5 w-3 align-[-1px]" style={{ background: "color-mix(in srgb, var(--context) 28%, transparent)" }} />{l === "tr" ? `Orta yarı: ${lc(UNI_PL[r.universe].tr, l)}` : `Middle half: ${lc(UNI_PL[r.universe].en, l)}`}</span>
          <span><i aria-hidden className="mr-1.5 inline-block w-4 border-t-[1.5px] border-dashed border-[var(--faint)] align-middle" />{l === "tr" ? "Medyan" : "Median"}</span>
        </div>
        <Note>{l === "tr" ? "Tablodaki bir göstergeye tıklayınca grafik ve başlık o göstergeye geçer." : "Pick a measure in the table below to move the chart and headline to it."}</Note>
      </div>
    </section>
  );
}

// ──────────────────────────────────────────────────────── among peers ──

export function PeerBlock({ rows, selected, bank, l, hrefFor }: { rows: PeerRow[]; selected: MetricKey | null; bank: string; l: Locale; hrefFor: (key: MetricKey) => string }) {
  if (!rows.length) return null;
  const r0 = rows[0];
  const universe = r0.universe;
  const groups: PeerRow["spec"]["group"][] = [];
  for (const r of rows) if (!groups.includes(r.spec.group)) groups.push(r.spec.group);
  const label = (r: PeerRow) => {
    const m = MET[r.spec.key];
    const name = m?.name[l] ?? r.spec.key;
    return r.spec.key === "total_assets" ? <span className="text-[15px] font-medium text-foreground">{name}</span> : (
      <Link href={hrefFor(r.spec.key)} scroll={false} className="text-[15px] font-medium text-foreground underline decoration-[var(--hair)] underline-offset-4 hover:decoration-[var(--data)]">{name}</Link>
    );
  };
  return (
    <section>
      <SectionHead title={l === "tr" ? "Emsaller arasında" : "Among peers"} meta={`${quarterShort(r0.period, l)} · ${uniCount(r0.n, universe, l)} · ${l === "tr" ? "denetimli, solo" : "audited, bank-only"}`} />
      <p className="mb-2.5 max-w-[90ch] text-[14px] leading-relaxed text-muted-foreground">
        {l === "tr"
          ? `Her gösterge tek emsal grubunda, aynı çeyrekte: ${bank} değeri, son sekiz çeyrekteki seyri ve ${uniCount(r0.n, universe, l)} arasındaki yeri. Sıra, iyiden kötüye.`
          : `Every measure on one peer group, at the same quarter: ${bank}'s value, its last eight quarters and where it sits among ${uniCount(r0.n, universe, l)}. Rank runs best to worst.`}
      </p>
      {/* desktop table */}
      <table className="hidden w-full border-collapse tabular-nums md:table">
        <thead>
          <tr className="text-[13px] text-faint">
            <th className="border-b border-foreground pb-2 pt-2.5 text-left font-normal">{l === "tr" ? "Gösterge" : "Measure"}</th>
            <th className="border-b border-foreground pb-2 pl-3.5 text-right font-normal">{quarterShort(r0.period, l)}</th>
            <th className="border-b border-foreground pb-2 pl-3.5 text-right font-normal">{l === "tr" ? "Çeyreklik" : "Quarter"}</th>
            <th className="border-b border-foreground pb-2 pl-3.5 text-right font-normal">{l === "tr" ? "Yıllık" : "Year"}</th>
            <th className="hidden border-b border-foreground pb-2 pl-3.5 text-right font-normal lg:table-cell">{l === "tr" ? "Son 8 çeyrek" : "Last 8 quarters"}</th>
            <th className="border-b border-foreground pb-2 pl-6 text-left font-normal">{l === "tr" ? `${UNI_PL[universe].tr} içinde` : `Among ${lc(UNI_PL[universe].en, l)}`}</th>
            <th className="border-b border-foreground pb-2 pl-3.5 text-right font-normal">{l === "tr" ? "Sıra" : "Rank"}</th>
          </tr>
        </thead>
        <tbody>
          {groups.map((g) => [
            <tr key={g}><td colSpan={7} className="border-b border-border pb-1 pt-4 text-left text-[13px] text-faint">{GROUP[g][l]}</td></tr>,
            ...rows.filter((r) => r.spec.group === g).map((r) => {
              const sel = r.spec.key === selected;
              const tint = sel ? { background: "color-mix(in srgb, var(--data) 7%, transparent)" } : undefined;
              return (
                <tr key={r.spec.key} style={tint}>
                  <td className="border-b border-hair py-2.5 text-left" style={sel ? { boxShadow: "inset 3px 0 0 var(--data)", paddingLeft: 12 } : undefined}>
                    {label(r)}
                    <div className="mt-0.5 text-[13px] text-faint">{MET[r.spec.key]?.def[l]}</div>
                  </td>
                  <td className="whitespace-nowrap border-b border-hair pl-3.5 text-right text-[15px] font-semibold text-foreground">{fmtMetric(r, r.value, l)}</td>
                  <td className="whitespace-nowrap border-b border-hair pl-3.5 text-right text-[14px] text-faint">{fmtChange(r, r.qoq, l)}</td>
                  <td className="whitespace-nowrap border-b border-hair pl-3.5 text-right text-[14px] text-faint">{fmtChange(r, r.yoy, l)}</td>
                  <td className="hidden border-b border-hair pl-3.5 lg:table-cell"><Spark values={r.series.map((s) => s.value)} /></td>
                  <td className="border-b border-hair pl-6"><Strip row={r} w={240} /></td>
                  <td className="whitespace-nowrap border-b border-hair pl-3.5 text-right text-[14px] text-muted-foreground"><b className="font-semibold text-foreground">{r.rank}.</b> / {r.n}</td>
                </tr>
              );
            }),
          ])}
        </tbody>
      </table>
      {/* phone list */}
      <div className="md:hidden">
        {groups.map((g) => (
          <div key={g}>
            <div className="border-b border-border pb-1 pt-3.5 text-[13px] text-faint">{GROUP[g][l]}</div>
            {rows.filter((r) => r.spec.group === g).map((r) => (
              <div key={r.spec.key} className="border-b border-hair pb-1 pt-2.5" style={r.spec.key === selected ? { background: "color-mix(in srgb, var(--data) 7%, transparent)", boxShadow: "inset 3px 0 0 var(--data)", paddingLeft: 10 } : undefined}>
                <div className="flex justify-between gap-3">
                  {label(r)}
                  <span className="text-[15px] font-semibold tabular-nums text-foreground">{fmtMetric(r, r.value, l)}</span>
                </div>
                <div className="mt-0.5 text-[13px] text-muted-foreground">
                  {fmtChange(r, r.yoy, l)} {l === "tr" ? "yıllık" : "on the year"} · <b className="font-semibold text-foreground">{r.rank}.</b> / {r.n}
                </div>
                <Strip row={r} w={300} />
              </div>
            ))}
          </div>
        ))}
      </div>
      <div className="mt-2.5 flex flex-wrap gap-x-5 gap-y-1.5 text-[13px] text-muted-foreground">
        <span><Swatch color="var(--data)" round />{bank}</span>
        <span><i aria-hidden className="mr-1.5 inline-block h-1.5 w-1.5 rounded-full bg-[var(--context)] align-middle" />{l === "tr" ? `Diğer ${lc(UNI_PL[universe].tr, l)}` : `Other ${lc(UNI_PL[universe].en, l)}`}</span>
        <span><Swatch color="color-mix(in srgb, var(--context) 28%, transparent)" />{l === "tr" ? "Orta yarı" : "Middle half"}</span>
        <span><i aria-hidden className="mr-1.5 inline-block h-3 w-0.5 bg-foreground align-[-2px]" />{l === "tr" ? "Medyan" : "Median"}</span>
        <span><i aria-hidden className="mr-1.5 inline-block w-2.5 border-t-[1.5px] border-dashed border-[var(--warning)] align-middle" />{l === "tr" ? "Yasal eşik" : "Regulatory minimum"}</span>
      </div>
    </section>
  );
}

// ──────────────────────────────────────────────── how the profit is made ──

const LINE: Record<ProfitLine, { name: L2; def: L2; worse: L2; adv: L2 }> = {
  nii: { name: t2("Net interest income", "Net faiz geliri"), def: t2("Interest income − interest expense", "Faiz gelirleri − faiz giderleri"), worse: t2("Net interest income is below the median", "Net faiz geliri medyanın altında"), adv: t2("higher interest income", "yüksek faiz geliri") },
  fees: { name: t2("Net fees and commissions", "Net ücret ve komisyon"), def: t2("Cards, payments, lending and brokerage fees", "Kart, ödeme, kredi ve aracılık ücretleri"), worse: t2("Fee income is below the median", "Ücret ve komisyon geliri medyanın altında"), adv: t2("strong fee income", "güçlü ücret geliri") },
  other: { name: t2("Other income, net", "Diğer gelirler, net"), def: t2("Trading and FX, dividends, other operating income", "Ticari kâr/zarar, temettü, diğer faaliyet gelirleri"), worse: t2("Other income trails the median", "Diğer gelirler medyanın gerisinde"), adv: t2("other income", "diğer gelirler") },
  provisions: { name: t2("Provisions", "Karşılık giderleri"), def: t2("Expected credit losses and other provisions", "Beklenen kredi zararı ve diğer karşılıklar"), worse: t2("Provisions cost more than the median", "Karşılık gideri medyanın üstünde"), adv: t2("lower provisions", "düşük karşılık gideri") },
  opex: { name: t2("Operating expenses", "Faaliyet giderleri"), def: t2("Personnel and other operating expenses", "Personel ve diğer faaliyet giderleri"), worse: t2("Operating costs are above the median", "Faaliyet giderleri medyanın üstünde"), adv: t2("low operating costs", "düşük faaliyet gideri") },
  other_items: { name: t2("Other items", "Diğer kalemler"), def: t2("Monetary position, equity-method results, discontinued operations", "Parasal pozisyon, iştirak kârları, durdurulan faaliyetler"), worse: t2("Other items trail the median", "Diğer kalemler medyanın gerisinde"), adv: t2("other items", "diğer kalemler") },
  tax: { name: t2("Tax", "Vergi"), def: t2("Tax charge for the period", "Dönem vergi gideri"), worse: t2("Tax takes more than the median", "Vergi yükü medyanın üstünde"), adv: t2("a lower tax charge", "düşük vergi") },
};
const PARTS: { k: ProfitLine; color: string; name: L2 }[] = [
  { k: "nii", color: "var(--data)", name: t2("Net interest", "Net faiz") },
  { k: "fees", color: "var(--chart-2)", name: t2("Fees", "Ücret") },
  { k: "other", color: "var(--chart-3)", name: t2("Other income", "Diğer gelir") },
  { k: "provisions", color: "var(--negative)", name: t2("Provisions", "Karşılık") },
  { k: "opex", color: "var(--chart-4)", name: t2("Operating expenses", "Faaliyet gideri") },
  { k: "other_items", color: "var(--chart-6)", name: t2("Other items", "Diğer kalemler") },
  { k: "tax", color: "var(--context)", name: t2("Tax", "Vergi") },
];

function DivBar({ v, m, total, w }: { v: number; m: number | null; total?: boolean; w: number }) {
  const D: [number, number] = [-6, 8];
  const bx = (x: number) => ((Math.min(Math.max(x, D[0]), D[1]) - D[0]) / (D[1] - D[0])) * w;
  const z = bx(0);
  const x = bx(v);
  return (
    <svg width="100%" height={22} viewBox={`0 0 ${w} 22`} preserveAspectRatio="none" aria-hidden className="block" style={{ maxWidth: w, minWidth: 80 }}>
      <line x1={z} x2={z} y1={1} y2={21} stroke="var(--border)" vectorEffect="non-scaling-stroke" />
      <rect x={Math.min(z, x)} y={6} width={Math.max(Math.abs(x - z), 1)} height={10} fill={total ? "var(--foreground)" : v >= 0 ? "var(--data)" : "var(--negative)"} />
      {m != null && <line x1={bx(m)} x2={bx(m)} y1={2} y2={20} stroke="var(--foreground)" strokeWidth={1.6} vectorEffect="non-scaling-stroke" />}
    </svg>
  );
}

function QuarterColumns({ qs, l, W, H, labels }: { qs: QuarterSlice[]; l: Locale; W: number; H: number; labels: boolean }) {
  const ups = qs.map((q) => PARTS.reduce((s, p) => s + Math.max(0, q[p.k]), 0));
  const dns = qs.map((q) => PARTS.reduce((s, p) => s + Math.min(0, q[p.k]), 0));
  const yA = Math.floor(Math.min(0, ...dns) / 2) * 2;
  const yB = Math.ceil(Math.max(0, ...ups) / 2) * 2 + 1;
  const cl = 34, cr = labels ? 110 : 8, ct = 16, cb = 28;
  const cy = (v: number) => ct + (1 - (v - yA) / (yB - yA)) * (H - ct - cb);
  const slot = (W - cl - cr) / qs.length;
  const bw = Math.min(54, slot * 0.56);
  const ticks: number[] = [];
  const step = yB - yA > 16 ? 4 : 2;
  for (let v = Math.ceil(yA / step) * step; v <= yB; v += step) ticks.push(v);
  const last = qs[qs.length - 1];
  const lab: [string, number][] = [];
  if (labels && last) {
    let up = 0, dn = 0;
    for (const p of PARTS) {
      const v = last[p.k];
      if (Math.abs(v) < 0.01) continue;
      lab.push([p.name[l], v > 0 ? up + v / 2 : dn + v / 2]);
      if (v > 0) up += v; else dn += v;
    }
    lab.sort((a, b) => cy(a[1]) - cy(b[1]));
  }
  let lastY = -99;
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={l === "tr" ? "Çeyreklik kâr ayrıştırması" : "Quarterly profit decomposition"} className="block max-w-full">
      {ticks.map((v) => (
        <g key={v}>
          <line x1={cl} x2={W - cr} y1={cy(v)} y2={cy(v)} stroke={v === 0 ? "var(--foreground)" : "var(--hair)"} />
          <text x={cl - 6} y={cy(v) + 4} textAnchor="end" fontSize={13} fill="var(--faint)">{v < 0 ? "−" : ""}{Math.abs(v)}</text>
        </g>
      ))}
      {qs.map((q, i) => {
        const x = cl + slot * i + (slot - bw) / 2;
        let up = 0, dn = 0;
        const rects = PARTS.map((p) => {
          const v = q[p.k];
          if (Math.abs(v) < 0.01) return null;
          const y0 = v > 0 ? cy(up + v) : cy(dn);
          const h = v > 0 ? cy(up) - cy(up + v) : cy(dn + v) - cy(dn);
          if (v > 0) up += v; else dn += v;
          return <rect key={p.k} x={x} y={y0} width={bw} height={Math.max(h, 0.5)} fill={p.color} stroke="var(--card)" strokeWidth={1} />;
        });
        return (
          <g key={q.period}>
            {rects}
            <circle cx={x + bw / 2} cy={cy(q.roa)} r={4.5} fill="var(--card)" stroke="var(--foreground)" strokeWidth={2} />
            <text x={x + bw / 2} y={cy(up) - 7} textAnchor="middle" fontSize={13} fontWeight={600} fill="var(--foreground)">{pct(q.roa, 1, l)}</text>
            <text x={x + bw / 2} y={H - 8} textAnchor="middle" fontSize={13} fill="var(--faint)">{l === "tr" ? `${q.period.slice(5)}Ç${q.period.slice(2, 4)}` : `Q${q.period.slice(5)} ${q.period.slice(2, 4)}`}</text>
          </g>
        );
      })}
      {lab.map(([n, m]) => {
        const y = Math.max(cy(m) + 4, lastY + 15);
        lastY = y;
        const lx = cl + slot * (qs.length - 1) + (slot + bw) / 2 + 8;
        return <text key={n} x={lx} y={y} fontSize={13} fill="var(--muted-foreground)">{n}</text>;
      })}
    </svg>
  );
}

export function ProfitBlock({ ps, qs, nii, bank, cpi, l, spanText }: { ps: ProfitStructure; qs: QuarterSlice[]; nii: NiiBridge | null; bank: string; cpi: number | null; l: Locale; spanText: string }) {
  const { me, median: md, rank } = ps;
  const diffs = PROFIT_LINES.map((k) => ({ k, d: me[k] - md[k] }));
  const worst = diffs.reduce((a, b) => (b.d < a.d ? b : a));
  const best = diffs.reduce((a, b) => (b.d > a.d ? b : a));
  const covers = me.roa >= md.roa;
  const headline =
    worst.d >= 0
      ? l === "tr" ? "Her kalemde medyanın üstünde ya da eşit" : "At or above the median on every line"
      : best.d <= 0
        ? l === "tr" ? "Her kalemde medyanın gerisinde" : "Behind the median on every line"
        : l === "tr"
          ? `${LINE[worst.k].worse.tr}; farkı ${LINE[best.k].adv.tr} ${covers ? "fazlasıyla kapatıyor" : "kapatmaya yetmiyor"}`
          : `${LINE[worst.k].worse.en}; ${LINE[best.k].adv.en} ${covers ? "more than makes up for it" : "does not make up for it"}`;
  const lev = ps.leverage.me;
  const bestTop = rank[best.k].rank === 1 ? (l === "tr" ? ` (${ps.n} banka arasında en iyisi)` : ` (the best of ${ps.n})`) : "";
  const lead =
    l === "tr"
      ? `₺100 ortalama aktif başına medyana göre fark ${lc(LINE[worst.k].name.tr, l)} kaleminde ${tlSigned(worst.d, l, 2, true)}, ${lc(LINE[best.k].name.tr, l)} kaleminde ${tlSigned(best.d, l, 2, true)}${bestTop}. Aktif kârlılığı ${pct(me.roa, 2, l)} (medyan ${pct(md.roa, 2, l)})${lev != null && ps.roe.me != null ? `; ${num(lev, 1, l)} katlık kaldıraçla özkaynak kârlılığı ${pct(ps.roe.me, 1, l)}` : ""}.`
      : `Per ₺100 of average assets, the gap to the median is ${tlSigned(worst.d, l, 2, true)} on ${lc(LINE[worst.k].name.en, l)} and ${tlSigned(best.d, l, 2, true)} on ${lc(LINE[best.k].name.en, l)}${bestTop}. Return on assets is ${pct(me.roa, 2, l)} against a median of ${pct(md.roa, 2, l)}${lev != null && ps.roe.me != null ? `; at ${num(lev, 1, l)}× leverage that is a ${pct(ps.roe.me, 1, l)} return on equity` : ""}.`;
  const realMe = realRate(ps.roe.me, cpi);
  const realMd = realRate(ps.roe.median, cpi);
  const diffCell = (d: number, dp = 2) => (
    <td className={`whitespace-nowrap border-b border-hair pl-2 sm:pl-3 text-right text-[14px] ${Math.abs(d) < 0.005 ? "text-faint" : d > 0 ? "text-[var(--positive)]" : "text-[var(--negative)]"}`}>{tlSigned(d, l, dp)}</td>
  );
  const rk = (k: ProfitLine | "roa") => <td className="hidden whitespace-nowrap border-b border-hair pl-2 sm:pl-3 text-right text-[14px] text-muted-foreground md:table-cell"><b className="font-semibold text-foreground">{rank[k].rank}.</b> / {rank[k].n}</td>;
  const lastQ = qs[qs.length - 1];
  const prevQ = qs[qs.length - 2];
  const move = lastQ && prevQ
    ? PARTS.map((p) => ({ p, d: lastQ[p.k] - prevQ[p.k] })).reduce((a, b) => (Math.abs(b.d) > Math.abs(a.d) ? b : a))
    : null;
  return (
    <section>
      <SectionHead title={l === "tr" ? "Kârlılığın yapısı" : "How the profit is made"} meta={`${spanText} · ${uniCount(ps.n, ps.universe, l)}`} />
      <h3 className="mb-1 mt-3.5 max-w-[46ch] text-[20px] font-semibold leading-tight tracking-[-0.015em] text-foreground md:text-[24px]">{headline}</h3>
      <p className="mb-1 mt-1.5 max-w-[88ch] text-[15px] leading-relaxed text-foreground">{lead}</p>
      <div className="mt-5 grid gap-8 lg:grid-cols-[minmax(0,1.12fr)_minmax(0,1fr)] lg:gap-12">
        <div>
          <Cap title={l === "tr" ? "₺100 ortalama aktif başına" : "Per ₺100 of average assets"} note={l === "tr" ? `son 12 ay · çubuk ${bank}, çizgi medyan` : `last 12 months · bar ${bank}, line median`} />
          <table className="w-full border-collapse tabular-nums">
            <thead>
              <tr className="text-[13px] text-faint">
                <th className="border-b border-foreground pb-2 text-left font-normal">{l === "tr" ? "Kalem" : "Line"}</th>
                <th className="hidden border-b border-foreground pb-2 sm:table-cell" />
                <th className="border-b border-foreground pb-2 pl-2 sm:pl-3 text-right font-normal">{bank}</th>
                <th className="border-b border-foreground pb-2 pl-2 sm:pl-3 text-right font-normal">{l === "tr" ? "Medyan" : "Median"}</th>
                <th className="border-b border-foreground pb-2 pl-2 sm:pl-3 text-right font-normal">{l === "tr" ? "Fark" : "Gap"}</th>
                <th className="hidden border-b border-foreground pb-2 pl-2 sm:pl-3 text-right font-normal md:table-cell">{l === "tr" ? "Sıra" : "Rank"}</th>
              </tr>
            </thead>
            <tbody>
              {PROFIT_LINES.map((k) => (
                <tr key={k}>
                  <td className="border-b border-hair py-2 text-left">
                    <div className="text-[15px] font-medium text-foreground">{LINE[k].name[l]}</div>
                    <div className="mt-0.5 hidden text-[13px] text-faint sm:block">{LINE[k].def[l]}</div>
                  </td>
                  <td className="hidden border-b border-hair pl-4 sm:table-cell"><DivBar v={me[k]} m={md[k]} w={180} /></td>
                  <td className="whitespace-nowrap border-b border-hair pl-2 sm:pl-3 text-right text-[15px] font-semibold text-foreground">{tl(me[k], l)}</td>
                  <td className="whitespace-nowrap border-b border-hair pl-2 sm:pl-3 text-right text-[14px] text-faint">{tl(md[k], l)}</td>
                  {diffCell(me[k] - md[k])}
                  {rk(k)}
                </tr>
              ))}
              <tr className="font-semibold">
                <td className="border-b border-hair border-t border-t-foreground py-2 text-left"><div className="text-[15px]">= {l === "tr" ? "Aktif kârlılığı" : "Return on assets"}</div><div className="mt-0.5 hidden text-[13px] font-normal text-faint sm:block">{l === "tr" ? "Net kâr ÷ ortalama aktifler" : "Net profit ÷ average assets"}</div></td>
                <td className="hidden border-b border-hair border-t border-t-foreground pl-4 sm:table-cell"><DivBar v={me.roa} m={md.roa} total w={180} /></td>
                <td className="whitespace-nowrap border-b border-hair border-t border-t-foreground pl-2 sm:pl-3 text-right text-[15px]">{pct(me.roa, 2, l)}</td>
                <td className="whitespace-nowrap border-b border-hair border-t border-t-foreground pl-2 sm:pl-3 text-right text-[14px] font-normal text-faint">{pct(md.roa, 2, l)}</td>
                <td className={`whitespace-nowrap border-b border-hair border-t border-t-foreground pl-2 sm:pl-3 text-right text-[14px] ${me.roa >= md.roa ? "text-[var(--positive)]" : "text-[var(--negative)]"}`}>{signed(me.roa - md.roa, 2, l)}</td>
                <td className="hidden whitespace-nowrap border-b border-hair border-t border-t-foreground pl-2 sm:pl-3 text-right text-[14px] font-normal text-muted-foreground md:table-cell"><b className="font-semibold text-foreground">{rank.roa.rank}.</b> / {rank.roa.n}</td>
              </tr>
              {lev != null && ps.leverage.median != null && (
                <tr className="text-faint">
                  <td className="border-b border-hair py-2 text-left"><div className="text-[15px]">× {l === "tr" ? "Kaldıraç" : "Leverage"}</div><div className="mt-0.5 hidden text-[13px] sm:block">{l === "tr" ? "Ortalama aktifler ÷ ortalama özkaynak" : "Average assets ÷ average equity"}</div></td>
                  <td className="hidden border-b border-hair sm:table-cell" />
                  <td className="whitespace-nowrap border-b border-hair pl-2 sm:pl-3 text-right text-[15px] font-semibold text-foreground">{num(lev, 1, l)}×</td>
                  <td className="whitespace-nowrap border-b border-hair pl-2 sm:pl-3 text-right text-[14px]">{num(ps.leverage.median, 1, l)}×</td>
                  <td className="border-b border-hair" />
                  <td className="hidden border-b border-hair md:table-cell" />
                </tr>
              )}
              {ps.roe.me != null && ps.roe.median != null && (
                <tr className="font-semibold">
                  <td className="border-b border-hair border-t border-t-foreground py-2 text-left"><div className="text-[15px]">= {l === "tr" ? "Özkaynak kârlılığı" : "Return on equity"}</div><div className="mt-0.5 hidden text-[13px] font-normal text-faint sm:block">{l === "tr" ? "Son 12 ay net kâr ÷ ortalama özkaynak" : "Last 12 months' net profit ÷ average equity"}</div></td>
                  <td className="hidden border-b border-hair border-t border-t-foreground sm:table-cell" />
                  <td className="whitespace-nowrap border-b border-hair border-t border-t-foreground pl-2 sm:pl-3 text-right text-[15px]">{pct(ps.roe.me, 1, l)}</td>
                  <td className="whitespace-nowrap border-b border-hair border-t border-t-foreground pl-2 sm:pl-3 text-right text-[14px] font-normal text-faint">{pct(ps.roe.median, 1, l)}</td>
                  <td className={`whitespace-nowrap border-b border-hair border-t border-t-foreground pl-2 sm:pl-3 text-right text-[14px] ${ps.roe.me >= ps.roe.median ? "text-[var(--positive)]" : "text-[var(--negative)]"}`}>{signed(ps.roe.me - ps.roe.median, 1, l)}</td>
                  <td className="hidden border-b border-hair border-t border-t-foreground md:table-cell" />
                </tr>
              )}
              {realMe != null && realMd != null && cpi != null && (
                <tr className="text-faint">
                  <td className="border-b border-hair py-2 text-left"><div className="text-[15px]">{l === "tr" ? "Enflasyondan arındırılmış" : "In real terms"}</div><div className="mt-0.5 hidden text-[13px] sm:block">{l === "tr" ? `12 aylık ortalama TÜFE ${pct(cpi, 1, l)} ile` : `Deflated by 12-month average CPI of ${pct(cpi, 1, l)}`}</div></td>
                  <td className="hidden border-b border-hair sm:table-cell" />
                  <td className={`whitespace-nowrap border-b border-hair pl-2 sm:pl-3 text-right text-[15px] font-semibold ${realMe < 0 ? "text-[var(--negative)]" : "text-foreground"}`}>{pct(realMe, 1, l)}</td>
                  <td className="whitespace-nowrap border-b border-hair pl-2 sm:pl-3 text-right text-[14px]">{pct(realMd, 1, l)}</td>
                  <td className="border-b border-hair" />
                  <td className="hidden border-b border-hair md:table-cell" />
                </tr>
              )}
            </tbody>
          </table>
          <Note>
            {l === "tr"
              ? "Her satırın medyanı ayrı hesaplanır; medyan sütunu toplanmaz. Fark yeşilse kalem kâra medyandan daha çok katkı veriyor. Sıra, kâra katkıya göre iyiden kötüye. Kalemler Finansallar'daki kâr köprüsüyle aynı; toplamları aktif kârlılığını verir."
              : "Each row's median is taken separately, so the median column does not add up. A green gap means the line adds more to profit than at the median bank. Rank runs from the line's largest contribution to profit to its smallest. The lines are the Financials profit bridge's, and they add up to return on assets."}
          </Note>
        </div>
        {(qs.length >= 2 || nii) && (
          <div>
            {qs.length >= 2 && <>
            <Cap title={l === "tr" ? "Çeyrek çeyrek aynı ayrıştırma" : "The same cut, quarter by quarter"} note={l === "tr" ? "₺100 aktif başına, yıllıklaştırılmış" : "per ₺100 of assets, annualised"} />
            <div className="hidden md:block"><QuarterColumns qs={qs} l={l} W={560} H={300} labels /></div>
            <div className="md:hidden"><QuarterColumns qs={qs} l={l} W={340} H={250} labels={false} /></div>
            <div className="mt-2.5 flex flex-wrap gap-x-5 gap-y-1.5 text-[13px] text-muted-foreground">
              {PARTS.filter((p) => qs.some((q) => Math.abs(q[p.k]) >= 0.01)).map((p) => <span key={p.k}><Swatch color={p.color} />{p.name[l]}</span>)}
              <span><i aria-hidden className="mr-1.5 inline-block h-2.5 w-2.5 rounded-full border-2 border-foreground align-[-1px]" />{l === "tr" ? "Aktif kârlılığı" : "Return on assets"}</span>
            </div>
            {move && lastQ && prevQ && (
              <Note>
                {l === "tr"
                  ? `${quarterShort(lastQ.period, l)}: aktif kârlılığı ${pct(prevQ.roa, 1, l)} → ${pct(lastQ.roa, 1, l)}; en büyük değişiklik ${lc(move.p.name.tr, l)} kaleminde (${tlSigned(move.d, l, 2, true)}).`
                  : `${quarterShort(lastQ.period, l)}: return on assets ${pct(prevQ.roa, 1, l)} → ${pct(lastQ.roa, 1, l)}; the largest change is in ${lc(move.p.name.en, l)} (${tlSigned(move.d, l, 2, true)}).`}
              </Note>
            )}
            </>}
            {nii && <NiiBlock b={nii} bank={bank} l={l} />}
          </div>
        )}
      </div>
    </section>
  );
}

// ────────────────────────────────────────────── the net interest bridge ──

const STEP: Record<NiiStep, { name: L2; plus: L2 }> = {
  loan_rate: { name: t2("Loan yield", "Kredi getirisi"), plus: t2("higher loan yields", "yüksek kredi getirisi") },
  loan_mix: { name: t2("Loans as a share of assets", "Kredilerin aktiflere oranı"), plus: t2("a loan-heavy balance sheet", "kredi ağırlıklı bilanço") },
  sec_rate: { name: t2("Securities yield", "Menkul kıymet getirisi"), plus: t2("higher securities yields", "yüksek menkul kıymet getirisi") },
  sec_mix: { name: t2("Securities as a share of assets", "Menkul kıymetlerin aktiflere oranı"), plus: t2("a large securities book", "yüksek menkul kıymet payı") },
  oth: { name: t2("Other interest income", "Diğer faiz gelirleri"), plus: t2("other interest income", "diğer faiz gelirleri") },
  dep_rate: { name: t2("Deposit cost", "Mevduat maliyeti"), plus: t2("cheap deposits", "ucuz mevduat") },
  dep_mix: { name: t2("Deposits as a share of assets", "Mevduatın aktiflere oranı"), plus: t2("a low deposit share", "düşük mevduat payı") },
  othF: { name: t2("Other funding cost", "Diğer fonlama maliyeti"), plus: t2("cheap market funding", "ucuz piyasa fonlaması") },
};

function NiiChart({ b, bank, l, W, phone }: { b: NiiBridge; bank: string; l: Locale; W: number; phone: boolean }) {
  const { total: A, me: Z } = b;
  const tot = l === "tr" ? "toplam" : "total";
  const sub: Record<NiiStep, string> = {
    loan_rate: `${pct(Z.loanY, 1, l)} · ${tot} ${pct(A.loanY, 1, l)}`,
    loan_mix: `${pct(Z.loanSh * 100, 1, l)} · ${tot} ${pct(A.loanSh * 100, 1, l)}`,
    sec_rate: `${pct(Z.secY, 1, l)} · ${tot} ${pct(A.secY, 1, l)}`,
    sec_mix: `${pct(Z.secSh * 100, 1, l)} · ${tot} ${pct(A.secSh * 100, 1, l)}`,
    oth: l === "tr" ? "Zorunlu karşılık, bankalar, para piyasası" : "Reserves, banks, money market",
    dep_rate: `${pct(Z.depC, 1, l)} · ${tot} ${pct(A.depC, 1, l)}`,
    dep_mix: `${pct(Z.depSh * 100, 1, l)} · ${tot} ${pct(A.depSh * 100, 1, l)}`,
    othF: l === "tr" ? "Alınan krediler, repo, ihraçlar" : "Borrowing, repo, issued securities",
  };
  type Row = { kind: "start" | "end" } | { kind: "grp"; label: string } | { kind: "step"; id: NiiStep; v: number };
  const rows: Row[] = [
    { kind: "start" },
    { kind: "grp", label: l === "tr" ? "Faiz gelirleri tarafı" : "Interest income side" },
    ...b.steps.slice(0, 5).map((s) => ({ kind: "step" as const, id: s.id, v: s.value })),
    { kind: "grp", label: l === "tr" ? "Faiz giderleri tarafı" : "Interest expense side" },
    ...b.steps.slice(5).map((s) => ({ kind: "step" as const, id: s.id, v: s.value })),
    { kind: "end" },
  ];
  // Running totals → the axis covers every bar end, zero and the references.
  let run = A.nii;
  const ends = [0, A.nii, Z.nii, ...(b.median != null ? [b.median] : []), ...(b.top ? [b.top.median] : [])];
  for (const s of b.steps) { run += s.value; ends.push(run); }
  const lo = Math.min(...ends), hi = Math.max(...ends);
  const LW = phone ? 0 : 210, VW = phone ? 56 : 66;
  const TRK = W - LW - VW - 8;
  const nx = (v: number) => LW + ((v - lo) / (hi - lo || 1)) * TRK;
  const RH = phone ? 44 : 36, LY = phone ? -9 : -2, BY = phone ? 9 : 0;
  const refs: [number, string][] = [];
  if (b.median != null) refs.push([b.median, `${l === "tr" ? "medyan" : "median"} ${tl(b.median, l)}`]);
  if (b.top) refs.push([b.top.median, `${l === "tr" ? "en büyük 7 banka medyanı" : "largest-7 median"} ${tl(b.top.median, l)}`]);
  // Each reference label gets its own line at the top, so two close medians never overprint.
  const top0 = 10 + refs.length * 16;
  const H = top0 + rows.reduce((a, r) => a + (r.kind === "grp" ? 22 : RH), 0) + 8;
  const fs = phone ? 13.5 : 14;
  let y = top0;
  run = A.nii;
  const out: ReactNode[] = [];
  refs.forEach(([v, t], i) => {
    const ty = 12 + i * 16;
    const tw = t.length * 7.2;
    const [tx, anchor]: [number, "start" | "end"] = nx(v) + 4 + tw <= W ? [nx(v) + 4, "start"] : nx(v) - 4 - tw >= 0 ? [nx(v) - 4, "end"] : [W, "end"];
    out.push(<line key={`r${i}`} x1={nx(v)} x2={nx(v)} y1={ty + 4} y2={H - 6} stroke="var(--faint)" strokeDasharray="3 3" />);
    out.push(<text key={`rt${i}`} x={tx} y={ty} textAnchor={anchor} fontSize={13} fill="var(--faint)">{t}</text>);
  });
  out.push(<line key="z" x1={nx(0)} x2={nx(0)} y1={top0 - 6} y2={H - 6} stroke="var(--border)" />);
  rows.forEach((r, i) => {
    if (r.kind === "grp") {
      out.push(<text key={i} x={0} y={y + 15} fontSize={13} fill="var(--faint)">{r.label}</text>);
      out.push(<line key={`${i}l`} x1={0} x2={W} y1={y + 20} y2={y + 20} stroke="var(--hair)" />);
      y += 22;
      return;
    }
    const cy = y + RH / 2;
    if (r.kind === "start" || r.kind === "end") {
      const v = r.kind === "start" ? A.nii : Z.nii;
      const label = r.kind === "start" ? (l === "tr" ? `${b.n} bankanın toplamı` : `Total of ${b.n} banks`) : bank;
      out.push(<text key={i} x={0} y={cy + 5 + LY + 2} fontSize={fs} fontWeight={650} fill="var(--foreground)">{label}</text>);
      out.push(<rect key={`${i}b`} x={Math.min(nx(0), nx(v))} y={cy - 7 + BY} width={Math.abs(nx(v) - nx(0))} height={14} fill={r.kind === "start" ? "var(--context)" : "var(--data)"} />);
      out.push(<text key={`${i}v`} x={W} y={cy + 5 + BY} textAnchor="end" fontSize={fs} fontWeight={700} fill="var(--foreground)">{tl(v, l)}</text>);
      out.push(r.kind === "start"
        ? <line key={`${i}l`} x1={0} x2={W} y1={y + RH} y2={y + RH} stroke="var(--hair)" />
        : <line key={`${i}l`} x1={0} x2={W} y1={y} y2={y} stroke="var(--foreground)" />);
      y += RH;
      return;
    }
    if (r.kind !== "step") return;
    const a = run, e = run + r.v;
    run = e;
    const zero = Math.abs(r.v) < 0.005;
    const col = zero ? "var(--faint)" : r.v >= 0 ? "var(--positive)" : "var(--negative)";
    out.push(<text key={i} x={0} y={cy + LY} fontSize={fs} fill="var(--foreground)">{STEP[r.id].name[l]}</text>);
    if (!phone) out.push(<text key={`${i}s`} x={0} y={cy + 13} fontSize={13} fill="var(--faint)">{sub[r.id]}</text>);
    out.push(<line key={`${i}c`} x1={nx(a)} x2={nx(a)} y1={y - RH / 2 + 4 + BY} y2={cy + 7 + BY} stroke="var(--border)" />);
    out.push(<rect key={`${i}b`} x={Math.min(nx(a), nx(e))} y={cy - 6 + BY} width={Math.max(Math.abs(nx(e) - nx(a)), 1.5)} height={12} fill={col} />);
    out.push(<text key={`${i}v`} x={W} y={cy + 4 + BY} textAnchor="end" fontSize={fs} fontWeight={600} fill={col}>{zero ? "±" : r.v >= 0 ? "+" : "−"}₺{num(r.v, 2, l)}</text>);
    y += RH;
  });
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={l === "tr" ? "Net faiz geliri köprüsü" : "Net interest income bridge"} className="block max-w-full">
      {out}
    </svg>
  );
}

export function NiiBlock({ b, bank, l }: { b: NiiBridge; bank: string; l: Locale }) {
  const sorted = [...b.steps].sort((x, y) => y.value - x.value);
  const pos2 = sorted.filter((s) => s.value > 0).slice(0, 2);
  const neg2 = sorted.filter((s) => s.value < 0).slice(-2).reverse();
  const below = b.median != null && b.me.nii < b.median;
  const upperHalf = b.top != null && b.top.rank <= Math.ceil(b.top.n / 2);
  const and = l === "tr" ? " ve " : " and ";
  const head =
    l === "tr"
      ? `Net faiz geliri medyanın ${below ? "altında" : "üstünde"}${b.top ? `, büyük bankaların ${upperHalf ? "üst" : "alt"} yarısında` : ""}${pos2.length ? `; ${pos2.map((s) => STEP[s.id].plus.tr).join(and)} taşıyor` : ""}`
      : `Net interest income is ${below ? "below" : "above"} the median${b.top ? `, in the ${upperHalf ? "upper" : "lower"} half of the largest banks` : ""}${pos2.length ? `; ${pos2.map((s) => STEP[s.id].plus.en).join(and)} carry it` : ""}`;
  const diffMed = b.median != null ? b.me.nii - b.median : null;
  const diffTot = b.me.nii - b.total.nii;
  const stepTxt = (s: { id: NiiStep; value: number }) => `${lc(STEP[s.id].name[l], l)} (${s.value >= 0 ? "+" : "−"}₺${num(s.value, 2, l)})`;
  const lead =
    l === "tr"
      ? `${bank} ₺100 aktiften ${tl(b.me.nii, l)} net faiz geliri bırakıyor${diffMed != null ? `: medyandan ${tl(Math.abs(diffMed), l)} ${diffMed >= 0 ? "fazla" : "az"}` : ""}, ${b.n} bankanın toplamından ${tl(Math.abs(diffTot), l)} ${diffTot >= 0 ? "fazla" : "az"}.${b.top ? ` En büyük 7 bankanın medyanı ${tl(b.top.median, l)}; ${bank} bu yedi banka arasında ${b.top.rank}. sırada.` : ""}${pos2.length ? ` Toplama göre en büyük artılar ${pos2.map(stepTxt).join(and)}` : ""}${neg2.length ? `${pos2.length ? "; " : " "}en büyük eksiler ${neg2.map(stepTxt).join(and)}` : ""}.`
      : `${bank} keeps ${tl(b.me.nii, l)} of net interest income per ₺100 of assets${diffMed != null ? `: ${tl(Math.abs(diffMed), l)} ${diffMed >= 0 ? "more" : "less"} than the median bank` : ""}, ${tl(Math.abs(diffTot), l)} ${diffTot >= 0 ? "more" : "less"} than the total of ${b.n} banks.${b.top ? ` The largest seven banks' median is ${tl(b.top.median, l)}; ${bank} ranks ${b.top.rank} of those seven.` : ""}${pos2.length ? ` Against the total, the largest pluses are ${pos2.map(stepTxt).join(and)}` : ""}${neg2.length ? `${pos2.length ? "; " : " "}the largest minuses ${neg2.map(stepTxt).join(and)}` : ""}.`;
  return (
    <div className="mt-8 border-t border-border pt-3.5">
      <Cap title={l === "tr" ? "Net faiz geliri: getiri mi, maliyet mi, bileşim mi?" : "Net interest income: yield, cost or mix?"} note={l === "tr" ? "₺100 ortalama aktif başına, son 12 ay" : "per ₺100 of average assets, last 12 months"} />
      <div className="mb-1 mt-2 text-[18px] font-semibold leading-snug tracking-[-0.01em] text-foreground">{head}</div>
      <p className="mb-2.5 text-[14px] leading-relaxed text-foreground">{lead}</p>
      <div className="hidden md:block"><NiiChart b={b} bank={bank} l={l} W={560} phone={false} /></div>
      <div className="md:hidden"><NiiChart b={b} bank={bank} l={l} W={340} phone /></div>
      <Note>
        {l === "tr"
          ? "Toplamdan bankaya köprü: her adım bir farkı tek başına değiştirir, adımlar toplanınca bankanın rakamı çıkar. Getiri ve maliyet: faiz ÷ ilgili ortalama bakiye; oran: ortalama bakiye ÷ ortalama aktifler. Karşılaştırma bu grafikte medyan değil toplamla yapılıyor, çünkü oran × pay ancak toplamda tutara eşit olur."
          : "From the total to the bank: each step changes one factor on its own, and the steps add up to the bank's figure. Yield and cost: interest ÷ the matching average balance; share: average balance ÷ average assets. The chart starts from the total, not the median, because yield × share equals the amount only in aggregate."}
      </Note>
    </div>
  );
}

// ──────────────────────────────── balance sheet, funding and loan quality ──

const MIX: Record<MixPart, { name: L2; def: L2; color: string }> = {
  loans: { name: t2("Loans", "Krediler"), def: t2("Net of expected credit losses, incl. leasing and factoring", "Net, beklenen zarar düşülmüş; kiralama ve faktoring dahil"), color: "var(--data)" },
  securities: { name: t2("Securities", "Menkul kıymetler"), def: t2("At fair value and at amortised cost", "Gerçeğe uygun değer ve itfa edilmiş maliyet"), color: "var(--chart-2)" },
  cash: { name: t2("Cash and central bank", "Nakit ve merkez bankası"), def: t2("Cash, central bank, banks, money market", "Nakit, merkez bankası, bankalar, para piyasası"), color: "var(--chart-3)" },
  other_assets: { name: t2("Other assets", "Diğer aktifler"), def: t2("Subsidiaries, fixed assets, derivatives, other", "İştirakler, duran varlıklar, türevler, diğer"), color: "var(--context)" },
  deposits: { name: t2("Deposits", "Mevduat"), def: t2("Deposits / participation funds", "Mevduat / katılım fonları"), color: "var(--data)" },
  borrowed: { name: t2("Funds borrowed", "Alınan krediler"), def: t2("Including subordinated debt", "Sermaye benzeri borçlar dahil"), color: "var(--chart-2)" },
  money_market: { name: t2("Money market", "Para piyasalarına borçlar"), def: t2("Repo and interbank", "Repo ve bankalararası"), color: "var(--chart-3)" },
  issued: { name: t2("Issued securities", "İhraç edilen menkul kıymetler"), def: t2("Bonds and bills", "Tahvil ve bonolar"), color: "var(--chart-6)" },
  other_liab: { name: t2("Other liabilities", "Diğer yükümlülükler"), def: t2("Derivatives, provisions, tax, other", "Türevler, karşılıklar, vergi, diğer"), color: "var(--context)" },
  equity: { name: t2("Equity", "Özkaynak"), def: t2("Shareholders' equity", "Özkaynaklar"), color: "var(--chart-4)" },
};

function ShareBar({ v, m, color, w, max = 0.8 }: { v: number; m: number | null; color: string; w: number; max?: number }) {
  const x = (t: number) => (Math.min(Math.max(t, 0), max) / max) * w;
  return (
    <svg width="100%" height={18} viewBox={`0 0 ${w} 18`} preserveAspectRatio="none" aria-hidden className="block" style={{ maxWidth: w, minWidth: 72 }}>
      <rect x={0} y={5} width={w} height={8} fill="var(--hair)" />
      <rect x={0} y={5} width={x(v)} height={8} fill={color} />
      {m != null && <line x1={x(m)} x2={x(m)} y1={1} y2={17} stroke="var(--foreground)" strokeWidth={1.6} vectorEffect="non-scaling-stroke" />}
    </svg>
  );
}

export function BalanceBlock({
  bm, stages, coverage, share, bank, l,
}: {
  bm: BalanceMix;
  stages: { rows: StageRow[]; universe: PeerUniverse; total: number | null } | null;
  coverage: PeerRow | null;
  share: { assets: [number | null, number | null]; deposits: [number | null, number | null] } | null;
  bank: string;
  l: Locale;
}) {
  const { me, median: md, prev } = bm;
  // A line the bank does not carry at all (a development bank's deposits) is not the story.
  const main = [...ASSET_PARTS, ...LIAB_PARTS].filter((k) => k !== "other_assets" && k !== "other_liab" && me[k] > 0.005);
  const big = main.map((k) => ({ k, d: me[k] - (md[k] ?? me[k]) })).reduce((a, b) => (Math.abs(b.d) > Math.abs(a.d) ? b : a));
  const isAsset = (ASSET_PARTS as readonly string[]).includes(big.k);
  const p0 = Math.round(me[big.k] * 100);
  const headline =
    l === "tr"
      ? `${MIX[big.k].name.tr} ${isAsset ? "aktiflerin" : "kaynakların"} %${p0}'${trPoss(p0)}; ${UNI_LOC[bm.universe]} medyan %${Math.round((md[big.k] ?? 0) * 100)}`
      : `${MIX[big.k].name.en} ${big.k === "securities" || big.k === "loans" || big.k === "deposits" || big.k === "issued" || big.k === "borrowed" ? "are" : "is"} ${Math.round(me[big.k] * 100)}% of ${isAsset ? "assets" : "funding"}; ${MEDIAN_OF[bm.universe].en} is ${Math.round((md[big.k] ?? 0) * 100)}%`;
  const s2 = stages?.rows.find((r) => r.stage === 2);
  const s3 = stages?.rows.find((r) => r.stage === 3);
  const ldrP = me.ldr != null ? Math.round(me.ldr * 100) : null;
  const ldrLead =
    ldrP == null
      ? l === "tr" ? "Bilançoda mevduat yok; fonlama borçlanma ve ihraçlarla." : "No deposits on the balance sheet: it is funded by borrowing and issued securities."
      : l === "tr"
        ? `Krediler mevduatın %${ldrP}'${trPoss(ldrP)} kadar (medyan %${md.ldr != null ? Math.round(md.ldr * 100) : "—"}).`
        : `Loans are ${ldrP}% of deposits (median ${md.ldr != null ? Math.round(md.ldr * 100) : "—"}%).`;
  const stageLead =
    s2?.coverage != null && s3?.coverage != null && s2.coverageRank && s3.coverageRank
      ? l === "tr"
        ? ` Yakın izlemedeki (2. aşama) kredilerin karşılık oranı ${pct(s2.coverage, 1, l)} (${rankText(s2.coverageRank.rank, s2.coverageRank.n, l)}), takipteki kredilerinki ${pct(s3.coverage, 1, l)} (${rankText(s3.coverageRank.rank, s3.coverageRank.n, l)}).`
        : ` Stage 2 (watch-list) loans are ${pct(s2.coverage, 1, l)} provisioned (${rankText(s2.coverageRank.rank, s2.coverageRank.n, l)}), non-performing loans ${pct(s3.coverage, 1, l)} (${rankText(s3.coverageRank.rank, s3.coverageRank.n, l)}).`
      : "";
  const growthTxt = (v: number | null) => (v == null ? "—" : signedPct(v, 1, l));
  const figs: [string, string, string][] = [
    [l === "tr" ? "Krediler ÷ mevduat" : "Loans ÷ deposits", ldrP == null ? "—" : pct(ldrP, 0, l), `${l === "tr" ? "medyan" : "median"} ${md.ldr != null ? pct(md.ldr * 100, 0, l) : "—"}`],
    [l === "tr" ? "Kredi büyümesi, yıllık" : "Loan growth, y/y", growthTxt(bm.loanGrowth), `${l === "tr" ? "medyan" : "median"} ${growthTxt(md.loanGrowth)} · nominal`],
    [l === "tr" ? "Mevduat büyümesi, yıllık" : "Deposit growth, y/y", growthTxt(bm.depositGrowth), `${l === "tr" ? "medyan" : "median"} ${growthTxt(md.depositGrowth)} · nominal`],
    [l === "tr" ? "Özkaynak ÷ aktifler" : "Equity ÷ assets", pct(me.equityToAssets * 100, 1, l), `${l === "tr" ? "medyan" : "median"} ${md.equityToAssets != null ? pct(md.equityToAssets * 100, 1, l) : "—"}`],
  ];
  if (share?.assets[0] != null) figs.push([l === "tr" ? "Sistemdeki payı: aktifler" : "Share of the system: assets", pct(share.assets[0] * 100, 1, l), share.assets[1] != null ? `${l === "tr" ? "bir yıl önce" : "a year ago"} ${pct(share.assets[1] * 100, 1, l)}` : ""]);
  if (share?.deposits[0] != null) figs.push([l === "tr" ? "Sistemdeki payı: mevduat" : "Share of the system: deposits", pct(share.deposits[0] * 100, 1, l), share.deposits[1] != null ? `${l === "tr" ? "bir yıl önce" : "a year ago"} ${pct(share.deposits[1] * 100, 1, l)}` : ""]);

  const mixRows = (title: string, parts: readonly MixPart[]) => [
    <tr key={`${title}-h`}><td colSpan={5} className="border-b border-border pb-1 pt-4 text-left text-[13px] text-faint">{title}</td></tr>,
    <tr key={`${title}-s`}>
      <td colSpan={5} className="pb-0.5 pt-1.5">
        <div className="my-0.5 flex h-3.5 overflow-hidden rounded-[2px]">
          {parts.map((k) => <i key={k} className="block h-full" style={{ width: `${Math.max(0, me[k]) * 100}%`, background: MIX[k].color, borderRight: "2px solid var(--card)" }} />)}
        </div>
      </td>
    </tr>,
    ...parts.map((k) => (
      <tr key={k}>
        <td className="border-b border-hair py-1.5 text-left">
          <div className="text-[15px] font-medium text-foreground"><Swatch color={MIX[k].color} />{MIX[k].name[l]}</div>
          <div className="mt-0.5 hidden text-[13px] text-faint sm:block">{MIX[k].def[l]}</div>
        </td>
        <td className="hidden border-b border-hair pl-4 sm:table-cell"><ShareBar v={me[k]} m={md[k]} color={MIX[k].color} w={170} /></td>
        <td className="whitespace-nowrap border-b border-hair pl-2 sm:pl-3 text-right text-[15px] font-semibold text-foreground">{pct(me[k] * 100, 1, l)}</td>
        <td className="whitespace-nowrap border-b border-hair pl-2 sm:pl-3 text-right text-[14px] text-faint">{md[k] != null ? pct((md[k] as number) * 100, 1, l) : "—"}</td>
        <td className="hidden whitespace-nowrap border-b border-hair pl-2 sm:pl-3 text-right text-[14px] text-faint md:table-cell">{prev ? signed((me[k] - prev[k]) * 100, 1, l) : "—"}</td>
      </tr>
    )),
  ];
  const STG: Record<1 | 2 | 3, [L2, L2]> = {
    1: [t2("Stage 1", "1. aşama"), t2("performing", "sorunsuz")],
    2: [t2("Stage 2", "2. aşama"), t2("watch list", "yakın izleme")],
    3: [t2("Stage 3", "3. aşama"), t2("non-performing", "takipteki")],
  };
  const cov = coverage?.series ?? [];
  const covNow = cov[cov.length - 1]?.value ?? null;
  const covAgo = cov[cov.length - 5]?.value ?? null;
  return (
    <section>
      <SectionHead title={l === "tr" ? "Bilanço, fonlama ve kredi kalitesi" : "Balance sheet, funding and loan quality"} meta={`${quarterShort(bm.period, l)} ${l === "tr" ? "sonu" : "end"} · ${uniCount(bm.n, bm.universe, l)}`} />
      <h3 className="mb-1 mt-3.5 max-w-[46ch] text-[20px] font-semibold leading-tight tracking-[-0.015em] text-foreground md:text-[24px]">{headline}</h3>
      <p className="mb-1 mt-1.5 max-w-[88ch] text-[15px] leading-relaxed text-foreground">{ldrLead}{stageLead}</p>
      <div className="mt-4 grid grid-cols-2 border-y border-border md:grid-cols-3 lg:grid-cols-6">
        {figs.map(([k, v, n]) => (
          <div key={k} className="border-b border-hair py-3 pr-3 lg:border-b-0 lg:border-r lg:pr-4 lg:last:border-r-0 [&:not(:first-child)]:lg:pl-4">
            <div className="text-[13px] text-faint">{k}</div>
            <div className="mt-1 text-[22px] font-semibold tabular-nums tracking-[-0.01em] text-foreground md:text-[24px]">{v}</div>
            <div className="mt-0.5 text-[13px] text-muted-foreground">{n}</div>
          </div>
        ))}
      </div>
      <div className="mt-6 grid gap-8 lg:grid-cols-[minmax(0,1.12fr)_minmax(0,1fr)] lg:gap-12">
        <div>
          <Cap title={l === "tr" ? "Bilançonun iki yüzü" : "Both sides of the balance sheet"} note={l === "tr" ? `toplamın yüzdesi · çubuk ${bank}, çizgi medyan` : `% of the total · bar ${bank}, line median`} />
          <table className="w-full border-collapse tabular-nums">
            <thead>
              <tr className="text-[13px] text-faint">
                <th className="border-b border-foreground pb-2 text-left font-normal">{l === "tr" ? "Kalem" : "Line"}</th>
                <th className="hidden border-b border-foreground pb-2 sm:table-cell" />
                <th className="border-b border-foreground pb-2 pl-2 sm:pl-3 text-right font-normal">{bank}</th>
                <th className="border-b border-foreground pb-2 pl-2 sm:pl-3 text-right font-normal">{l === "tr" ? "Medyan" : "Median"}</th>
                <th className="hidden border-b border-foreground pb-2 pl-2 sm:pl-3 text-right font-normal md:table-cell">{l === "tr" ? "Yıllık" : "Year"}</th>
              </tr>
            </thead>
            <tbody>
              {mixRows(l === "tr" ? "Aktifler: para nerede" : "Assets: where the money is", ASSET_PARTS)}
              {mixRows(l === "tr" ? "Pasifler: para nereden" : "Liabilities: where it comes from", LIAB_PARTS)}
            </tbody>
          </table>
          <Note>{l === "tr" ? `Yıllık: payın ${quarterShort(prevPeriod(bm.period), l)} sonuna göre değişimi, puan.` : `Year: change in the share since ${quarterShort(prevPeriod(bm.period), l)}, in points.`}</Note>
        </div>
        <div>
          {stages && (
            <>
              <Cap title={l === "tr" ? "Kredilerin aşamaları ve ayrılan karşılık" : "Loan stages and their provisions"} note={stages.total != null ? `${money(stages.total, l)} ${l === "tr" ? "brüt kredi" : "gross loans"}` : undefined} />
              <table className="w-full border-collapse tabular-nums">
                <thead>
                  <tr className="text-[13px] text-faint">
                    <th className="border-b border-foreground pb-2 text-left font-normal">{l === "tr" ? "Aşama" : "Stage"}</th>
                    <th className="border-b border-foreground pb-2 pl-3.5 text-left font-normal">{l === "tr" ? "Kredilerdeki payı" : "Share of loans"}</th>
                    <th className="border-b border-foreground pb-2 pl-3.5 text-left font-normal">{l === "tr" ? "Karşılık oranı" : "Coverage"}</th>
                  </tr>
                </thead>
                <tbody>
                  {stages.rows.map((r) => {
                    const cell = (v: number | null, m: number | null, rk: StageRow["shareRank"], max: number, color: string, dp: number) =>
                      v == null ? <span className="text-faint">—</span> : r.stage === 1 ? (
                        <>
                          <div className="text-[15px] font-semibold text-foreground">{pct(v, dp, l)}</div>
                          <div className="mt-0.5 text-[13px] text-faint">{l === "tr" ? "medyan" : "median"} {pct(m, dp, l)}</div>
                        </>
                      ) : (
                        <>
                          <ShareBar v={v / 100} m={m == null ? null : m / 100} color={color} w={140} max={max} />
                          <div className="mt-1 text-[13px] text-faint"><b className="font-semibold text-foreground">{pct(v, 1, l)}</b> · {l === "tr" ? "medyan" : "median"} {pct(m, 1, l)}{rk ? ` · ${rk.rank}./${rk.n}` : ""}</div>
                        </>
                      );
                    return (
                      <tr key={r.stage} className="align-top">
                        <td className="border-b border-hair py-2 text-left"><div className="whitespace-nowrap text-[15px] font-medium text-foreground">{STG[r.stage][0][l]}</div><div className="mt-0.5 text-[13px] text-faint">{STG[r.stage][1][l]}</div></td>
                        <td className="border-b border-hair py-2 pl-3.5">{cell(r.share, r.shareMedian, r.shareRank, 0.2, "var(--warning)", 1)}</td>
                        <td className="border-b border-hair py-2 pl-3.5">{cell(r.coverage, r.coverageMedian, r.coverageRank, 1, "var(--data)", 2)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </>
          )}
          {coverage && covNow != null && (
            <div className="mt-7">
              <Cap title={l === "tr" ? "Takipteki kredi karşılık oranı" : "NPL coverage"} note={l === "tr" ? "son 8 çeyrek · emsallerin orta yarısıyla" : "last 8 quarters · against the peers' middle half"} />
              <FrontChart
                series={[{ id: "bank", pts: coverage.series, kind: "hero", label: bank }]}
                freq="Q"
                dp={1}
                locale={l}
                title={l === "tr" ? "Karşılık oranı" : "NPL coverage"}
                freqLabel={l === "tr" ? "çeyreklik · denetimli" : "quarterly · audited"}
                source={l === "tr" ? "Denetimli çeyreklik raporlar" : "Audited quarterly filings"}
                height={240}
                compactHeight={220}
                reference={{ pts: coverage.bands.map((b) => ({ period: b.period, value: b.mid })), label: l === "tr" ? "Medyan" : "Median" }}
                band={coverage.bands}
                endLabels="dot"
              />
              {covAgo != null && (
                <Note>
                  {l === "tr"
                    ? `Karşılık oranı bir yıl önce ${pct(covAgo, 1, l)}, şimdi ${pct(covNow, 1, l)}. Ayrıntısı Risk ve sermaye görünümünde.`
                    : `Coverage was ${pct(covAgo, 1, l)} a year ago and is ${pct(covNow, 1, l)} now. More in the Risk and capital view.`}
                </Note>
              )}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

const prevPeriod = (p: string) => `${Number(p.slice(0, 4)) - 1}${p.slice(4)}`;

