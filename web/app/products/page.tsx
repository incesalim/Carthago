import { createText } from "@/i18n/text";
/**
 * Products — the product-shelf benchmark: which bank offers which products, with
 * every "has it" backed by the bank's own published page. 32 banks × 100
 * attributes, from a frozen research snapshot in D1 (src/products/build.py).
 *
 * Chapter-frame page: computed findings above the evidence grid. Product presence is a STRATEGY signal, not a quality score — a thin
 * digital bank is thin by design. Two numbers stay separate on purpose: evidence
 * coverage (about us) and verified shelf breadth (about the bank).
 */
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import type { Metadata } from "next";
import { getProductBenchmark, type ProductBenchmark } from "@/app/lib/products";
import { Vital } from "@/app/components/desk";
import { nf } from "@/app/lib/chart-format";
import {
  ReportDirectory,
  ReportHeader,
  SectorContents,
  SectorFooter,
  SectorGrid,
  SectorMetrics,
  SectorPanel,
  SectorReport,
  SectorSection,
} from "@/app/components/sector-report";
import ProductMatrix from "./ProductMatrix";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Products — Turkish bank product-shelf benchmark",
  description:
    "Which Turkish bank offers which products, every 'has it' backed by the bank's own published page — deposits, lending, cards, investment, insurance, SME, trade finance and treasury.",
  // UNLISTED: reachable by direct URL, but kept out of search engines (and the
  // nav + sitemap). noindex here rather than a robots.txt Disallow, which would
  // publicly list the path.
  robots: { index: false, follow: false },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

const pct = (x: number) => `${Math.round(x * 100)}%`;

export default async function ProductsPage() {
  const tx = await getText();
  const data = await getProductBenchmark();

  if (!data.snapshot || !data.banks.length) {
    return (
      <SectorReport>
        <ReportHeader
          crumbs={[{ label: "Banks", href: "/banks" }, { label: "Products" }]}
          title={tx("Product shelves")}
          description={tx("Which bank sells which product, each answer backed by the bank's own published page.")}
        />
        <SectorSection
          id="overview"
          title={tx("No data yet")}
          description={tx("The product-shelf snapshot has not been loaded yet. This page fills in once it is.")}
        >
          <div />
        </SectorSection>
        <SectorFooter />
      </SectorReport>
    );
  }

  const findings = computeFindings(data, tx.locale);
  const tiers = computeTiers(data, tx.locale);

  return (
    <SectorReport>
      <ReportHeader
        crumbs={[{ label: "Banks", href: "/banks" }, { label: "Products" }]}
        title={tx("Product shelves")}
        description={tx("The rest of the site measures what banks earn. This page measures what they sell: which bank offers which product, each answer backed by the bank's own published page. A broad shelf is a strategy, not a mark of quality.")}
        record={<>{tx("Snapshot ")}<b className="font-normal text-foreground">{data.snapshot}</b>{tx(" · banks' own product pages")}</>}
      />
      <SectorContents
        sections={[
          { id: "overview", label: "The snapshot" },
          { id: "findings", label: "What the shelf shows" },
          { id: "matrix", label: "Evidence matrix" },
          { id: "tiers", label: "Common and rare products" },
          { id: "method", label: "How this was compiled" },
        ]}
      />
      <SectorMetrics title="The snapshot">
        <Vital label={tx("Banks")} value={String(data.nBanks)} note={tx("Every bank with a researched shelf.")} />
        <Vital label={tx("Products checked")} value={String(data.nAttrs)} note={tx("Deposits, lending, cards, investment, insurance, business banking, trade finance and treasury.")} />
        <Vital label={tx("Answers")} value={nf(data.nCells, 0)} note={tx("One per bank and product.")} />
        <Vital label={tx("Evidence links")} value={nf(data.nUrls, 0)} note={tx("Pages on the banks' own sites.")} />
        <Vital label={tx("Uncited answers")} value="0" note={tx("Every “has it” links to its evidence.")} />
      </SectorMetrics>

      <SectorSection
        id="findings"
        title={tx("What the shelf shows")}
        description={tx("Counts computed from the matrix below.")}
      >
        <SectorGrid columns={3}>
          {findings.map((f) => (
            <SectorPanel key={f.stat + f.cap}>
              <div className="text-[30px] font-semibold leading-none tracking-tight tabular-nums text-foreground">
                {f.stat}
                {f.unit && <span className="text-[16px] font-medium text-muted-foreground"> {f.unit}</span>}
              </div>
              <p className="mt-3 text-[14px] leading-relaxed text-muted-foreground">
                <strong className="font-semibold text-foreground">{f.head}</strong> {f.cap}
              </p>
            </SectorPanel>
          ))}
        </SectorGrid>
      </SectorSection>

      <SectorSection
        id="matrix"
        title={tx("Evidence matrix")}
        description={tx("Pick a product block, filter by peer group or find a bank. Select a cell for the answer and the bank's own evidence link; select a bank for its shelf profile.")}
      >
        <ProductMatrix data={data} />
      </SectorSection>

      <SectorSection
        id="tiers"
        title={tx("Common and rare products")}
        description={tx("The share of banks offering each product. It is computed only for the {0} products confirmed at {1} or more banks; where fewer were confirmed, the count is shown instead and is a floor.", { 0: tiers.enoughCount, 1: data.minVer })}
      >
        <SectorPanel>
          <div className="space-y-6">
            {tiers.groups.map((g) => (
              <div key={g.title}>
                <h3 className="mb-2.5 flex flex-wrap items-baseline gap-x-2 text-[14px] font-semibold tracking-tight text-foreground">
                  {tx(g.title)}
                  <span className="text-[12.5px] font-normal text-muted-foreground">{g.band} · {g.rows.length}</span>
                </h3>
                <div className="grid gap-1.5 sm:grid-cols-2 lg:grid-cols-3">
                  {g.rows.map((a) => (
                    <div key={a.code} className="flex items-center gap-3 rounded-[6px] border border-border px-3 py-2">
                      <span className="min-w-[38px] text-right text-[13px] font-semibold tabular-nums text-foreground">{a.enough ? pct(a.pen ?? 0) : String(a.yes)}</span>
                      <span className="text-[13px] leading-snug text-muted-foreground">{tx(a.label)}</span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </SectorPanel>
      </SectorSection>

      <SectorSection id="method" title={tx("How this was compiled")}>
        <SectorGrid columns={2}>
          <SectorPanel title={tx("Four answers, each meaning something different")}>
            <ul className="space-y-1.5 text-[14px] leading-relaxed text-muted-foreground">
              <li><b className="font-semibold text-foreground">{tx("Has it.")}</b> {tx("The bank's own page shows the product, and the page is linked.")}</li>
              <li><b className="font-semibold text-foreground">{tx("No.")}</b> {tx("The category page was checked and the product is absent.")}</li>
              <li><b className="font-semibold text-foreground">{tx("Partial.")}</b> {tx("Offered through a subsidiary or agency, at branches only, or to one segment.")}</li>
              <li><b className="font-semibold text-foreground">{tx("Unverified.")}</b> {tx("We could not confirm it either way. This is a gap in our research, not in the bank's shelf.")}</li>
            </ul>
          </SectorPanel>
          <SectorPanel title={tx("A link is not always proof")}>
            <p className="text-[14px] leading-relaxed text-muted-foreground">{tx("A check can confirm that a link exists, not that the linked page carries the claim. A fee schedule proves a product is sold, not that the bank owns the company behind it. Ownership is only provable from a subsidiary list or a KAP filing.")}</p>
          </SectorPanel>
          <SectorPanel title={tx("Two biases, and how they are handled")}>
            <div className="space-y-2 text-[14px] leading-relaxed text-muted-foreground">
              <p>{tx("Research depth varies by bank, so ranking banks on raw “has it” counts would make a less-researched bank look thin. Research coverage and shelf breadth are therefore reported separately.")}</p>
              <p>{tx("Where a product was simply missing from a page, researchers often recorded “unverified” rather than “no”. That is why the share of banks is computed only for products with enough confirmed answers.")}</p>
            </div>
          </SectorPanel>
          <SectorPanel title={tx("Known gaps")}>
            <p className="text-[14px] leading-relaxed text-muted-foreground">{tx("Treasury products and subsidiaries carry the most unverified answers, because banks rarely list derivatives or subsidiary detail on their websites. Snapshots are added over time and never overwrite one another.")}</p>
          </SectorPanel>
        </SectorGrid>
      </SectorSection>

      <ReportDirectory
        title="Related"
        links={[
          { href: "/banks", title: "Banks", description: "Every bank's audited filings" },
          { href: "/cross-bank", title: "Compare", description: "Banks side by side, metric by metric" },
          { href: "/ownership", title: "Ownership", description: "Shareholders and subsidiaries" },
        ]}
      />
      <SectorFooter />
    </SectorReport>
  );
}

// ---- computed brief + tiers ------------------------------------------------

interface Finding { stat: string; unit?: string; head: string; cap: string }

function computeFindings(data: ProductBenchmark, locale = "en"): Finding[] {
  const tx = createText(locale);
  const attr = (c: string) => data.attrs.find((a) => a.code === c);
  const offers = (b: ProductBenchmark["banks"][number], c: string) => b.cells[c]?.v === "yes";
  const insurers = attr("J03")?.yes ?? 0;
  const sellers = data.banks.filter((b) => {
    const v = b.cells["E07"]?.v;
    return v === "yes" || v === "partial";
  }).length;
  const state = data.banks.filter((b) => b.cluster === "State deposit");
  const stateInsurers = state.filter((b) => offers(b, "J03")).length;
  const forexBanks = data.banks.filter((b) => offers(b, "D08")).map((b) => b.ticker);
  const crypto = attr("D12")?.yes ?? 0;
  const enough = data.attrs.filter((a) => a.enough).length;
  const entry = data.attrs.filter((a) => a.enough && (a.pen ?? 0) >= 0.9).length;
  const bottom5 = [...data.banks].sort((a, b) => a.shelf - b.shelf).slice(0, 5);
  const lo = bottom5.length ? Math.min(...bottom5.map((b) => b.shelf)) : null;
  const hi = bottom5.length ? Math.max(...bottom5.map((b) => b.shelf)) : null;
  const digital = bottom5.filter((b) => b.cluster.startsWith("Digital")).length;

  const out: Finding[] = [
    { stat: `${insurers}`, unit: `/ ${sellers}`,
      head: tx("Banks that own an insurer."),
      cap: tx("Of {0} banks selling insurance, {1} own the insurance company; the rest sell as agents.", { 0: sellers, 1: insurers }) },
  ];
  if (state.length) {
    out.push({ stat: `${stateInsurers}`, unit: `/ ${state.length}`,
      head: tx("State banks with an insurer of their own."),
      cap: stateInsurers === 0
        ? tx("None owns one, so their insurance income comes from distribution.")
        : tx("{0} of the {1} state deposit banks own one.", { 0: stateInsurers, 1: state.length }) });
  }
  out.push(
    { stat: `${entry}`, unit: `/ ${enough}`,
      head: tx("Products nearly every bank offers."),
      cap: tx("{0} of the {1} well-covered products are offered by 90% or more of banks.", { 0: entry, 1: enough }) },
    { stat: `${forexBanks.length}`, unit: tx(forexBanks.length === 1 ? "bank" : "banks"),
      head: tx("Leveraged forex."),
      cap: forexBanks.length
        ? tx("Offered by {0}. Crypto trading is offered by {1}.", { 0: forexBanks.join(", "), 1: crypto })
        : tx("No bank offers it. Crypto trading is offered by {0}.", { 0: crypto }) },
  );
  if (lo != null && hi != null) {
    out.push({ stat: `${Math.round(lo * 100)}–${Math.round(hi * 100)}%`,
      head: tx("The five narrowest shelves."),
      cap: tx("{0}. {1} of the five are digital banks.", { 0: bottom5.map((b) => b.ticker).join(", "), 1: digital }) });
  }
  return out;
}

interface TierGroup { title: string; band: string; rows: ProductBenchmark["attrs"] }
function computeTiers(data: ProductBenchmark, locale = "en"): { enoughCount: number; groups: TierGroup[] } {
  const tx = createText(locale);
  const scored = data.attrs.filter((a) => a.enough).sort((a, b) => (b.pen ?? 0) - (a.pen ?? 0));
  const thin = data.attrs
    .filter((a) => !a.enough)
    .sort((a, b) => b.yes + b.no + b.partial - (a.yes + a.no + a.partial));
  const band = (lo: number, hi: number) => scored.filter((a) => (a.pen ?? 0) >= lo && (a.pen ?? 0) < hi);
  return {
    enoughCount: scored.length,
    groups: [
      { title: "Offered almost everywhere", band: tx("90% of banks or more"), rows: band(0.9, 1.01) },
      { title: "Common", band: tx("75 to 90%"), rows: band(0.75, 0.9) },
      { title: "Offered by some", band: tx("25 to 75%"), rows: band(0.25, 0.75) },
      { title: "Rare", band: tx("under 25%"), rows: band(0, 0.25) },
      { title: "Too few answers to compute", band: tx("banks offering it, confirmed at fewer than {0}", { 0: data.minVer }), rows: thin },
    ].filter((g) => g.rows.length),
  };
}
