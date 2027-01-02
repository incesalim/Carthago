/**
 * /ownership — who owns Türkiye's banks, and what the banks own.
 *
 * KAP Genel Bilgi Formu rows (§5 shareholders, §7 subsidiaries; refreshed
 * weekly) weighted by each bank's latest audited assets. Every figure, order
 * and headline is computed in lib/ownership-view.ts; lib/ownership-registry.json
 * says only who a filed name belongs to. ?focus=TICKER and #bank-TICKER open
 * that bank's row in the register.
 */
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import type { Metadata } from "next";
import BankMark from "@/app/components/BankMark";
import { ListPage } from "@/app/components/front/ListFront";
import { ReportDirectory, SectorContents, SectorFooter } from "@/app/components/sector-report";
import { bankSummaries } from "@/app/lib/audit";
import { bankDisplayName } from "@/app/lib/bank_names";
import { sectorOwnership } from "@/app/lib/kap";
import { buildOwnershipView, type JointInstitution } from "@/app/lib/ownership-view";
import CompanyMatrix from "./CompanyMatrix";
import Mosaic from "./Mosaic";
import Register from "./Register";
import { pct, pctPoss, trInCount, type Lang } from "./format";
import s from "./ownership.module.css";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkish Banks — Ownership & Subsidiaries",
  description: "Who owns Türkiye's banks, weighted by assets, and which companies the banks own, from KAP public disclosures.",
  alternates: { canonical: "/ownership" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

const TOP_OWNERS = 10;

function Marks({ tickers }: { tickers: string[] }) {
  return <span className={s.marks}>{tickers.map((x) => <span key={x} title={bankDisplayName(x)}>
    <BankMark ticker={x} size={20} /><span className="sr-only">{bankDisplayName(x)}</span>
  </span>)}</span>;
}

function Joint({ j, l }: { j: JointInstitution; l: Lang }) {
  // A bar needs room for its parts; a set of small stakes reads better as a list.
  const wide = j.total >= 12, phone = Math.min(...j.links.map((x) => x.pct)) >= 6.5;
  return <div className={s.joint}>
    <div className={s.jointName}><b>{j.name}</b><small>{j.what}</small></div>
    <div className={s.jointParts}>
      <div className={s.jointBar} data-wide={wide || undefined} data-phone={phone || undefined}>{j.links.map((x) => <span key={x.ticker} style={{ width: `${x.pct}%` }} title={`${bankDisplayName(x.ticker)} ${pct(x.pct, l)}`}>
        {x.pct >= 2.5 && <BankMark ticker={x.ticker} size={18} />}<span className="sr-only">{bankDisplayName(x.ticker)}</span>
        {x.pct >= 7 && <span data-tight={x.pct < 20 || undefined}>{pct(x.pct, l)}</span>}
      </span>)}</div>
      <div className={s.jointList} data-wide={!wide || undefined} data-phone={!phone || undefined}>{j.links.map((x) => <span key={x.ticker} title={bankDisplayName(x.ticker)}>
        <BankMark ticker={x.ticker} size={18} /><span className="sr-only">{bankDisplayName(x.ticker)}</span>{pct(x.pct, l, x.pct < 1 ? 2 : 1)}
      </span>)}</div>
    </div>
    <b className={s.jointTotal}>{pct(j.total, l)}</b>
  </div>;
}

interface Props { searchParams: Promise<{ focus?: string | string[] }> }

export default async function OwnershipPage({ searchParams }: Props) {
  const tx = await getText();
  const l: Lang = tx.locale === "tr" ? "tr" : "en";
  const t = (en: string, tr: string) => (l === "tr" ? tr : en);
  const { focus } = await searchParams;
  const [rows, summaries] = await Promise.all([
    sectorOwnership(),
    // Without the audit tables (a local dev DB) the register still reads.
    bankSummaries().catch(() => []),
  ]);
  const assets = Object.fromEntries(summaries.map((b) => [b.bank_ticker, b.total_assets]));
  const view = buildOwnershipView(rows, assets, l);
  const { banks, totals, owners, countries } = view;

  // ---- dates ----------------------------------------------------------
  const month = (iso: string) => new Intl.DateTimeFormat(l === "tr" ? "tr-TR" : "en-GB", { month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(iso));
  const quarter = (p: string) => t(`Q${p.slice(-1)} ${p.slice(0, 4)}`, `${p.slice(0, 4)} ${p.slice(-1)}. çeyrek`);
  const shown = new Set(banks.map((b) => b.ticker));
  const periods = summaries.filter((b) => shown.has(b.bank_ticker) && b.total_assets != null && b.latest_period).map((b) => b.latest_period as string).sort();
  const oldest = periods[0], newest = periods.at(-1);
  const assetDate = !newest ? null : oldest === newest ? quarter(newest)
    : t(`each bank's latest report, ${quarter(oldest)} to ${quarter(newest)}`, `her bankanın son raporu, ${quarter(oldest)} ile ${quarter(newest)} arası`);

  // ---- computed statements ---------------------------------------------
  const r = Math.round;
  const top = owners[0];
  const named = countries.filter((c) => c.code !== "INT");
  const stateNames = owners.filter((o) => o.kind === "state").slice(0, 3).map((o) => o.short).join(", ");
  const withCompanies = banks.filter((b) => Object.keys(b.companies).length)
    .sort((a, b) => Object.values(b.companies).flat().length - Object.values(a.companies).flat().length || b.weight - a.weight || a.name.localeCompare(b.name, "tr"));
  const named11 = view.lines.filter((x) => x.id !== "other");
  const mostBanks = Math.max(0, ...named11.map((x) => x.banks));
  const common = named11.filter((x) => x.banks === mostBanks).map((x) => x.name.toLocaleLowerCase(l === "tr" ? "tr" : "en"));
  const jointBanks = view.joint.filter((j) => j.bank), jointOther = view.joint.filter((j) => !j.bank);

  const sections = [
    ...(totals ? [{ id: "owners", label: t("Largest owners", "En büyük sahipler") }] : []),
    { id: "register", label: t("Bank by bank", "Banka banka") },
    ...(withCompanies.length ? [{ id: "companies", label: t("Banks' companies", "Bankaların şirketleri") }] : []),
    ...(view.joint.length ? [{ id: "joint", label: t("Jointly owned", "Ortak kurumlar") }] : []),
  ];

  return <ListPage
    crumbs={[{ label: t("Banks", "Bankalar"), href: "/banks" }, { label: t("Ownership", "Ortaklık yapısı") }]}
    name={t("Ownership", "Ortaklık yapısı")}
    headline={totals
      ? t(`The state owns ${r(totals.state)}% of Turkish banking, foreigners own ${r(totals.foreign)}%`, `Bankacılığın ${pctPoss(totals.state)} devletin, ${pctPoss(totals.foreign)} yabancıların`)
      : t("Who owns the banks", "Bankaların sahipleri")}
    lede={totals && view.coverage != null
      ? t(`Each owner's stake is weighted by the size of the bank's assets. The count covers the owners ${banks.length} banks report to KAP; those banks hold ${r(view.coverage)}% of the assets of the ${banks.length + view.missing.length} banks we follow.`,
        `Her ortağın payı, bankanın varlık büyüklüğüyle ağırlıklandırıldı. ${banks.length} bankanın KAP'a bildirdiği ortaklar sayıldı; bu bankalar izlediğimiz ${banks.length + view.missing.length} bankanın varlıklarının ${pctPoss(view.coverage)}.`)
      : t("Who owns Türkiye's banks and what the banks own, as reported to KAP.", "Türkiye'deki bankaların sahipleri ve bankaların sahip oldukları, KAP bildirimlerinden.")}
    record={<>
      {view.latestFiling && <div>{t(`Ownership: KAP, latest filing ${month(view.latestFiling)}, read every week`, `Ortaklık: KAP, son bildirim ${month(view.latestFiling)}, her hafta okunuyor`)}</div>}
      {assetDate && <div>{t(`Assets: ${assetDate}`, `Varlıklar: ${assetDate}`)}</div>}
    </>}
    front={<div className={s.root}>
      <SectorContents front={[{ id: "front-headline", label: t("Summary", "Özet") }]} sections={sections} />
      {totals && <Mosaic banks={banks} totals={totals} notes={{
        state: stateNames,
        foreign: t(`Owners from ${named.length} countries`, `${named.length} ülkeden ortak`),
        private: t("Holding companies, families, staff pension funds", "Holdingler, aileler, çalışan vakıfları"),
        rest: t("Listed shares and holders not named", "Borsadaki paylar ve adı açıklanmayanlar"),
      }} />}

      {totals && top && <section id="owners" className={s.section} aria-labelledby="owners-title">
        <header className={s.head}><div>
          <h2 id="owners-title">{t(`Largest owner: ${top.name}, ${r(top.share)}% of assets`, `En büyük sahip ${top.name}: varlıkların ${pctPoss(top.share)}`)}</h2>
          <p>{t("An owner's stakes in all banks are added up.", "Bir ortağın bütün bankalardaki payları toplandı.")}</p>
        </div></header>
        <div className={s.two}>
          <div>
            <h3>{t(`The ${Math.min(TOP_OWNERS, owners.length)} largest owners`, `En büyük ${Math.min(TOP_OWNERS, owners.length)} sahip`)}</h3>
            <p className={s.sub}>{t("Share of assets, and the banks they own", "Varlıklardaki pay ve sahip olduğu bankalar")}</p>
            {owners.slice(0, TOP_OWNERS).map((o) => <div key={o.owner} className={s.bar} data-kind={o.kind}>
              <span className={s.barName}>{o.name}</span>
              <span className={s.barTrack}><span className={s.barFill} style={{ width: `${(62 * o.share) / top.share}%` }} /><Marks tickers={o.banks} /></span>
              <b>{pct(o.share, l)}</b>
            </div>)}
          </div>
          {countries.length > 0 && <div data-narrow>
            <h3>{view.gulfShare != null && view.gulfShare >= 20
              ? t(`${r(view.gulfShare)}% of the foreign share comes from the Gulf`, `Yabancı payın ${pctPoss(view.gulfShare)} Körfez ülkelerinden`)
              : t("Where the foreign owners are from", "Yabancı ortakların ülkeleri")}</h3>
            <p className={s.sub}>{t("Country of the foreign owner, share of assets", "Yabancı ortağın ülkesi, varlıklardaki pay")}</p>
            {countries.filter((c) => c.share >= 0.1).map((c) => <div key={c.code} className={s.bar} data-kind="foreign">
              <span className={s.barName}>{c.name}</span>
              <span className={s.barTrack}><span className={s.barFill} style={{ width: `${(62 * c.share) / countries[0].share}%` }} /><Marks tickers={c.banks} /></span>
              <b>{pct(c.share, l)}</b>
            </div>)}
          </div>}
        </div>
      </section>}

      <section id="register" className={s.section} aria-labelledby="register-title">
        <header className={s.head}><div>
          <h2 id="register-title">{t("The owners, bank by bank", "Banka banka ortaklar")}</h2>
          <p>{t("Open a row for all shareholders and the companies the bank owns.", "Bir satırı açınca bütün ortaklar ve bankanın sahip olduğu şirketler görünür.")}</p>
        </div></header>
        <Register banks={banks} lines={view.lines} initialOpen={(Array.isArray(focus) ? focus[0] : focus)?.toUpperCase()} year={Number(view.latestFiling?.slice(0, 4) ?? 0)} weighted={!!totals} />
        <p className={s.note}>
          {view.missing.length > 0 && t(`${view.missing.length} banks have no ownership form on KAP and are not listed: ${view.missing.map(bankDisplayName).join(", ")}. `, `KAP'ta ortaklık formu bulunmayan ${view.missing.length} banka listede yok: ${view.missing.map(bankDisplayName).join(", ")}. `)}
          {t("A filing made years ago stands until the structure changes. “Other shareholders” is not the free float; it adds up the stakes a bank does not itemise and those of index funds.", "Yıllar önce yapılmış bir bildirim, yapı değişmediği sürece geçerlidir. “Diğer ortaklar” halka açıklık oranı değildir; bankanın tek tek açıklamadığı payların ve endeks fonlarının toplamıdır.")}
        </p>
      </section>

      {withCompanies.length > 0 && <section id="companies" className={s.section} aria-labelledby="companies-title">
        <header className={s.head}>
          <div>
            <h2 id="companies-title">{common.length
              ? t(`The banks' companies: most common is ${common.join(" and ")}, at ${mostBanks} of ${withCompanies.length} banks`, `Bankaların şirketleri: en yaygın iş ${common.join(" ve ")}, ${withCompanies.length} bankanın ${trInCount(mostBanks)}`)
              : t("The banks' companies", "Bankaların şirketleri")}</h2>
            <p><span className={s.wideOnly}>{t("Each dot is a company.", "Her nokta bir şirket.")} </span>{t("Institutions the banks share are listed further down.", "Ortak kullanılan kurumlar aşağıda ayrıca yer alıyor.")}</p>
          </div>
          <div className={s.key}><span><span className={s.dot} />{t("stake of 50% or more", "payı %50 ve üstü")}</span><span><span className={s.dot} data-minor="" />{t("below 50%", "%50'nin altı")}</span></div>
        </header>
        <CompanyMatrix banks={withCompanies} lines={view.lines} />
        <p className={s.note}>{t(`Only the ${withCompanies.length} banks that file KAP's detailed form list their companies. A bank missing here may still be in that business.`, `Şirket listesini KAP'ta yalnızca ayrıntılı form dolduran ${withCompanies.length} banka veriyor. Listede olmaması, bankanın o işi yapmadığı anlamına gelmez.`)}</p>
      </section>}

      {view.joint.length > 0 && <section id="joint" className={s.section} aria-labelledby="joint-title">
        <header className={s.head}><div>
          <h2 id="joint-title">{t("Institutions the banks own together", "Bankaların birlikte sahip olduğu kurumlar")}</h2>
          <p>{t("The figure on the right adds up the stakes of the banks shown. The grey part belongs to other owners.", "Sağdaki oran, listedeki bankaların toplam payıdır. Gri kısım diğer ortaklarındır.")}</p>
        </div></header>
        {[{ name: t("Banks owned by other banks", "Bankaların ortak olduğu bankalar"), list: jointBanks }, { name: t("Institutions shared by the sector", "Sektörün ortak kurumları"), list: jointOther }].map((g) => g.list.length
          ? <div key={g.name}><h3 className={s.jointGroup}>{g.name}</h3>{g.list.map((j) => <Joint key={j.id} j={j} l={l} />)}</div> : null)}
      </section>}

      <p className={s.source}>{t("Source: KAP general information forms (shareholders and subsidiaries) and the banks' audited reports (unconsolidated assets). TEB Holding belongs half to BNP Paribas and half to the Çolakoğlu Group, so its stake is split in two.", "Kaynak: KAP genel bilgi formları (ortaklar ve iştirakler) ve bankaların bağımsız denetim raporları (konsolide olmayan varlıklar). TEB Holding'in yarısı BNP Paribas'a, yarısı Çolakoğlu Grubu'na ait olduğundan payı ikiye bölündü.")}</p>
    </div>}
  >
    <ReportDirectory title="Related" links={[
      { href: "/banks", title: "Banks", description: "Size, returns, asset quality and capital, bank by bank" },
      { href: "/cross-bank", title: "Compare", description: "Banks side by side, metric by metric" },
      { href: "/actions", title: "Actions", description: "Buybacks, issues and capital events" },
    ]} />
    <SectorFooter />
  </ListPage>;
}
