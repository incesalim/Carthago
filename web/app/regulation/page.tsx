/**
 * /regulation — what the rules are, and what changed.
 *
 * Three layers, and the page never blurs them:
 *
 *   COMPILED     the state band and the loan growth caps are parsed from the
 *                instruments' own text; the policy rate is reconciled against
 *                EVDS. No figure here comes from a language model.
 *   SYNTHESIZED  the changelog is written from those same instruments by the
 *                weekly briefing model. Every claim carries the instrument it
 *                cites — an uncited claim is not published — and where the
 *                parser has read the same figure the two are compared: a match
 *                prints ✓, a conflict prints ✗ with what the instrument says.
 *   ABSENT       capital-adequacy and credit-card rules are published in BDDK
 *                Tebliğ / Resmî Gazete. The archive lists the Gazette's banking
 *                acts (since 2026-12-19), but their figures are not read, so
 *                these sections are shown empty rather than estimated.
 *
 * Balance-sheet consequences (what reserves cost, how the corridor transmits)
 * belong on /liquidity, /rates and /deposits — not here.
 *
 * Design + rationale: docs/knowledge/regulation-tab-redesign-v4-2026-07-13.md
 */
import { ReportDirectory, ReportHeader, SectorContents, SectorFooter, SectorGrid, SectorMetrics, SectorPanel, SectorReport, SectorSection } from "@/app/components/sector-report";
import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import type { Metadata } from "next";
import { latestRegulationBriefing, newsLookupBySourceIds, newsSourceSummary, type NewsItem } from "@/app/lib/news";
import { Vital } from "@/app/components/desk";
import { signed } from "@/app/lib/prose";
import {
  bankNames,
  buildChangelog,
  capTracker,
  classifyInstrument,
  decisionLags,
  deriveCorridor,
  derivePolicyPath,
  deriveGrowthCaps,
  deriveReserves,
  licences,
  meetingsHeld,
  parseBoardDecision,
  policyRateFromEvds,
  rateChanges,
  regulationFeed,
  reserveCellLabel,
  reserveRatioSeries,
  type ChangeRow,
  type InstrumentKind,
  type LicenceKind,
} from "@/app/lib/regulation";
import { ruleReads, readTotals, reserveVerdict, verdict, type Verdict } from "@/app/lib/rule-reads";
import Archive, { type ArchiveRow } from "./Archive";
import PolicyPath from "./PolicyPath";
import ReserveRatio from "./ReserveRatio";
import SmallMultiplesTrend from "@/app/components/SmallMultiplesTrend";

export const dynamic = "force-dynamic";

const pageMetadata: Metadata = {
  title: "Turkish Banking Regulation — the rules, and what changed",
  description:
    "The policy corridor, reserve requirements and loan growth caps Turkish banks comply with today, and every rule change dated and linked to the instrument that made it.",
  alternates: { canonical: "/regulation" },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

const MONTHS = ["", "January", "February", "March", "April", "May", "June", "July",
  "August", "September", "October", "November", "December"];
const SHORT = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function shortDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  return m ? `${Number(m[3])} ${SHORT[Number(m[2])]}` : iso.slice(0, 10);
}
function longDate(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  return m ? `${Number(m[3])} ${SHORT[Number(m[2])]} ${m[1]}` : iso;
}
const pct = (v: number) => v.toFixed(v % 1 === 0 ? 0 : 2);
const cap = (v: number) => (v % 1 === 0 ? String(v) : v.toFixed(1));

const LICENCE_LABEL: Record<LicenceKind, string> = {
  operating: "operating licence",
  establishment: "permission to establish",
  revocation: "licence revoked",
};

/** Shortened section names for the changelog's category chips. */
const CHIP: Record<string, { label: string; cls: string }> = {
  "Monetary Policy Stance": { label: "Corridor", cls: "border-data text-data" },
  "Loan Growth Caps": { label: "Loan caps", cls: "border-chart-5 text-foreground" },
  "Regulations on RRs": { label: "Reserves", cls: "border-chart-4 text-foreground" },
  "Regulations for TL Deposit Share": { label: "TL share", cls: "border-border text-muted-foreground" },
  "Other Regulatory Actions": { label: "Other", cls: "border-border text-muted-foreground" },
};

export default async function RegulationPage() {
  const tx = await getText();
  // One source language (Turkish, since 2026-12-19); the English page is its
  // translation. Briefing bullets carry both (text_tr written first from the
  // Turkish sources, text its English); instrument titles are the Turkish
  // originals with an English title stored for display. Data text is printed
  // as stored — never run through the UI dictionary.
  const isTr = tx.locale === "tr";
  const said = (r: ChangeRow) => (isTr ? (r.textTr ?? r.text) : r.text);
  // "FX deposits · ≤1 month": each half is site copy, the maturity carries a number.
  const reserveLabel = (c: Parameters<typeof reserveCellLabel>[0]) =>
    reserveCellLabel(c)
      .split(" · ")
      .map((part) => {
        const m = /^≤(\d+) (month|year)$/.exec(part);
        if (m && isTr) return `≤${m[1]} ${m[2] === "month" ? "ay" : "yıl"}`;
        return tx(part);
      })
      .join(" · ");
  const cited = (r: ChangeRow) => (isTr ? r.title : (r.titleEn ?? r.title));
  const [feed, evds, banks, summary, briefing, ratios, reads] = await Promise.all([
    regulationFeed(),
    policyRateFromEvds(),
    bankNames(),
    newsSourceSummary(),
    latestRegulationBriefing(),
    reserveRatioSeries(),
    ruleReads(),
  ]);

  const corridor = deriveCorridor(feed);
  const reserves = deriveReserves(feed);
  const caps = deriveGrowthCaps(feed);
  const tracker = await capTracker(feed);
  const path = derivePolicyPath(feed);
  const changes = rateChanges(path);
  const held = meetingsHeld(path);
  const lastChange = changes[changes.length - 1] ?? null;
  // The second reader (DeepSeek, gated): a check mark where it read the same
  // figure, the parser's figure kept and flagged where it read another, and a
  // model-only figure only where its reading passed every gate (rule-reads.ts).
  const vPolicy = verdict(reads, "policy_rate", corridor?.policy ?? null, corridor?.decidedAt ?? null);
  const vLending = verdict(reads, "on_lending", corridor?.lending ?? null, corridor?.decidedAt ?? null);
  const vBorrowing = verdict(reads, "on_borrowing", corridor?.borrowing ?? null, corridor?.decidedAt ?? null);
  const lending = corridor?.lending ?? (vLending?.state === "model_only" ? vLending.model : null);
  const borrowing = corridor?.borrowing ?? (vBorrowing?.state === "model_only" ? vBorrowing.model : null);
  const capVerdict = (c: { keys?: string[]; next: number; since?: string }): Verdict | null => {
    const vs = (c.keys ?? []).map((k) => verdict(reads, `cap:${k}`, c.next, c.since ?? null));
    return vs.find((v) => v?.state === "disagree") ?? (vs.length > 0 && vs.every((v) => v?.state === "agree") ? vs[0] : null);
  };
  const reservesId = reserves ? feed.find((it) => it.url === reserves.url)?.external_id : undefined;
  const reservesRead = reservesId ? reads.find((r) => r.externalId === reservesId) : undefined;
  const totals = readTotals(reads);
  const mark = (v: Verdict | null) => {
    if (!v) return null;
    if (v.state === "agree") {
      return (
        <span className="ml-1 text-[11px] text-faint" title={tx("DeepSeek read the same figure from the release text ({0}).", { 0: longDate(v.date) })}>
          {tx("✓ model")}
        </span>
      );
    }
    if (v.state === "disagree") {
      return (
        <span
          className="ml-1 text-[11px] font-semibold text-negative"
          title={tx("DeepSeek read a different figure from the release of {0}. The parsed figure is shown and the difference is under review.", { 0: longDate(v.date) })}
        >
          {tx("model reads {0}%", { 0: pct(v.model) })}
        </span>
      );
    }
    return (
      <span className="ml-1 text-[11px] font-semibold text-warning" title={tx("Read by DeepSeek only, from the release of {0}: every number appears in the text and matches the value in force.", { 0: longDate(v.date) })}>
        {tx("model reading")}
      </span>
    );
  };
  const reconciled =
    corridor != null && evds != null ? Math.abs(corridor.policy - evds.value) < 0.01 : false;

  // The changelog: the briefing's claims, re-keyed on the date of the instrument
  // each one cites. An uncited claim is dropped — a model sentence a reader
  // cannot check is not something to publish.
  const lookup = briefing
    ? await newsLookupBySourceIds(
        briefing.categories.flatMap((c) =>
          c.bullets.flatMap((b) =>
            b.source_ids.map((id) => {
              const [source, external_id] = id.split(":", 2);
              return { source, external_id };
            }),
          ),
        ),
      )
    : new Map();
  const changelog = buildChangelog(briefing, lookup, corridor, reserves, caps);
  const nAgree = changelog.filter((r) => r.agrees).length;
  const nConflict = changelog.filter((r) => r.conflicts).length;

  const byMonth = new Map<string, ChangeRow[]>();
  for (const r of changelog) {
    const k = r.date.slice(0, 7);
    if (!byMonth.has(k)) byMonth.set(k, []);
    byMonth.get(k)!.push(r);
  }

  const sections = new Map<string, ChangeRow[]>();
  for (const r of changelog) {
    if (!sections.has(r.category)) sections.set(r.category, []);
    sections.get(r.category)!.push(r);
  }

  const lags = decisionLags(feed);
  const meanLag = lags.length ? Math.round(lags.reduce((s, r) => s + r.lagDays, 0) / lags.length) : 0;
  const lic = licences(lags, banks);

  const tcmbTotal = summary.find((s) => s.source === "tcmb")?.total ?? 0;
  const bddkTotal = summary.find((s) => s.source === "bddk")?.total ?? 0;
  const heldTotal = tcmbTotal + bddkTotal;

  const kindOf = new Map<NewsItem, InstrumentKind>(feed.map((it) => [it, classifyInstrument(it)]));
  const rows: ArchiveRow[] = feed
    .map((item) => {
      const d = parseBoardDecision(item.title);
      const pub = item.published_at.slice(0, 10);
      return {
        item,
        kind: kindOf.get(item)!,
        decidedAt: d?.decidedAt ?? pub,
        decidedIsFallback: d == null,
        lagDays: d ? Math.round((Date.parse(pub) - Date.parse(d.decidedAt)) / 86_400_000) : null,
        decisionNo: d?.decisionNo ?? null,
      };
    })
    .sort((a, b) => b.decidedAt.localeCompare(a.decidedAt))
    .slice(0, 220)
    .map((r, i) => (i < 120 ? r : { ...r, item: { ...r.item, body_text: null } }));

  const capsItem = caps ? feed.find((it) => it.url === caps.url) : undefined;
  const capsTitle = caps ? (isTr || !capsItem?.title_en ? caps.title : capsItem.title_en) : "";
  const consumerCap = caps?.caps.find((c) => c.label === "General-purpose & vehicle") ?? caps?.caps[0];
  const anchor = feed[0]?.published_at.slice(0, 10) ?? null;
  // The reserve change's maintenance date stays in the instrument after it has
  // passed; "binds" and the Ahead table are only for a date still to come.
  const today = new Date().toISOString().slice(0, 10);
  const bindsAhead = reserves?.bindsOn != null && reserves.bindsOn >= today;
  const lastRule = feed.find((it) => {
    const k = kindOf.get(it);
    return k === "rule" || k === "rate";
  })?.published_at.slice(0, 10);

  return (
    <SectorReport>
      <ReportHeader
        crumbs={[{ label: "More" }, { label: "Regulation" }]}
        title={tx("Regulation")}
        description={tx("The rules the banks work under as they stand today: the policy-rate corridor, reserve requirements and loan growth caps, every change with a link to the instrument that made it, and the regulators' full archive.")}
        record={
          <>{tx("In force ")}<b className="font-normal text-foreground">{tx(anchor ? longDate(anchor) : "—")}</b>
            {lastRule && (
              <>{tx(" · last rule change ")}<b className="font-normal text-foreground">{tx(shortDate(lastRule))}</b></>
            )}
            {reserves?.bindsOn && (
              <>{tx(bindsAhead ? " · reserve ratios bind " : " · reserve ratios in force since ")}<b className="font-normal text-foreground">{tx(shortDate(reserves.bindsOn))}</b></>
            )}
          </>
        }
      />
      <SectorContents sections={[{ id: "overview", label: "The state today" }, { id: "caps", label: "Loan growth caps" }, { id: "changes", label: "What changed" }, { id: "instruments", label: "Policy rate and reserves" }, { id: "in-force", label: "In force" }, { id: "ahead", label: "Ahead" }, { id: "archive", label: "Archive" }]} />

      <SectorMetrics title="The state today">
        <Vital
          label={tx("Policy rate")}
          value={corridor ? pct(corridor.policy) : "—"}
          unit={corridor ? "%" : undefined}
          note={
            corridor ? (
              <>
                {held > 0 && <>{tx("Held ")}<b className="font-semibold text-foreground">{tx(held)}{tx(held === 1 ? " meeting" : " meetings")}</b>. </>}
                {lastChange && <>{tx("Last change ")}{tx(longDate(lastChange.date))}.</>}
                {evds && !reconciled && (
                  <span className="font-semibold text-negative">{tx(" EVDS reports ")}{tx(pct(evds.value))}%.</span>
                )}
                {mark(vPolicy)}
              </>
            ) : (
              "not stated in the last release"
            )
          }
        />
        <Vital
          label={tx("O/N lending")}
          value={lending != null ? pct(lending) : "—"}
          unit={lending != null ? "%" : undefined}
          note={
            corridor && lending != null ? (
              <>
                {/* The lending leg sits above policy by construction, so this is "+" today
                    — but the sign comes off the number, not the template. */}
                <b className="font-semibold text-foreground">
                  {tx(signed(
                    Math.round((lending - corridor.policy) * 100),
                    (v) => `${v}bp`,
                  ))}
                </b>{" "}{tx("over the policy rate.")}{mark(vLending)}</>
            ) : (
              "not stated in the last release"
            )
          }
        />
        <Vital
          label={tx("O/N borrowing")}
          value={borrowing != null ? pct(borrowing) : "—"}
          unit={borrowing != null ? "%" : undefined}
          note={
            borrowing != null && lending != null ? (
              <>{tx("Corridor")}{" "}
                <b className="font-semibold text-foreground">
                  {tx(Math.round((lending - borrowing) * 100))}{tx("bp")}</b>{" "}{tx("wide.")}{mark(vBorrowing)}</>
            ) : (
              "not stated in the last release"
            )
          }
        />

        {reserves?.changes.slice(0, 2).map((c) => (
          <Vital
            key={c.label}
            label={reserveLabel(c)}
            value={pct(c.next)}
            unit="%"
            note={
              <>
                <span className="font-mono">
                  <s className="text-faint">{tx(pct(c.prev))}%</s> →{" "}
                  <b className="font-semibold text-foreground">{tx(pct(c.next))}%</b>
                </span>
                {mark(reserveVerdict(reservesRead, c))}
                {reserves.bindsOn && (
                  <>
                    {" "}
                    {bindsAhead ? (
                      <span className="font-semibold text-warning">{tx("Binds ")}{tx(longDate(reserves.bindsOn))}.</span>
                    ) : (
                      <span className="text-muted-foreground">{tx("In force since ")}{tx(longDate(reserves.bindsOn))}.</span>
                    )}
                  </>
                )}
              </>
            }
          />
        ))}

        {consumerCap && (
          <Vital
            label={tx("Consumer loan cap")}
            value={cap(consumerCap.next)}
            unit="%"
            note={
              <>
                <span className="font-mono">
                  <s className="text-faint">{tx(cap(consumerCap.prev))}%</s> →{" "}
                  <b className="font-semibold text-foreground">{tx(cap(consumerCap.next))}%</b>
                </span>{" "}{tx("over 8 weeks. ")}<a href="#caps" className="font-semibold text-primary">{tx("All caps →")}</a>
              </>
            }
          />
        )}
      </SectorMetrics>

      {/* ── loan growth caps ─────────────────────────────────────────────── */}
      {caps && caps.caps.length > 0 && (
        <SectorSection id="caps" title={tx("Loan growth caps")} description={tx("Eight-week limits. A bank that exceeds one holds additional reserves.")}>
          <div className="grid grid-cols-1 gap-x-10 gap-y-5 rounded-[10px] border border-border bg-card px-5 py-4 lg:grid-cols-2">
            <table className="w-full border-collapse self-start">
              <thead>
                <tr>
                  {["8-week growth limit", "Was", "Now", "Δ"].map((h, i) => (
                    <th
                      key={h}
                      className={`border-b border-foreground pb-1.5 text-[12px] font-normal text-faint ${
                        i === 0 ? "text-left" : "pl-2 text-right"
                      }`}
                    >
                      {tx(h)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {caps.caps.map((c) => (
                  <tr key={c.label}>
                    <td className="border-b border-hair py-1.5 text-[12.5px] font-medium text-foreground">
                      {tx(c.label)}
                      {mark(capVerdict(c))}
                    </td>
                    <td className="border-b border-hair py-1.5 pl-2 text-right font-mono text-[11px] tabular-nums text-faint">
                      <s>{tx(cap(c.prev))}%</s>
                    </td>
                    <td className="border-b border-hair py-1.5 pl-2 text-right font-mono text-[12.5px] font-semibold tabular-nums text-foreground">
                      {tx(cap(c.next))}%
                    </td>
                    <td className="border-b border-hair py-1.5 pl-2 text-right font-mono text-[11px] tabular-nums text-muted-foreground">
                      {tx(c.next > c.prev ? "+" : "−")}
                      {tx(cap(Math.abs(c.next - c.prev)))}{tx("pp")}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            <div>
              <p className="mb-2 text-[12px] leading-relaxed text-muted-foreground">{tx("The caps apply to a ")}<b className="font-semibold text-foreground">{tx("restricted base")}</b>{tx(": export, investment, agriculture, tradesmen, KOSGEB and CGF loans are exempt, and the limits are enforced ")}<b className="font-semibold text-foreground">{tx("bank by bank")}</b>.
              </p>
              <p className="mb-2 text-[12px] leading-relaxed text-muted-foreground">
                <b className="font-semibold text-foreground">{tx("Sector growth below is the pace, not the compliance test.")}</b>{" "}{tx("Commercial balances include the exempt loans, so those panels can run above a cap without any bank breaching it. Consumer general-purpose and vehicle loans have no exemption and come closest.")}</p>
              <p className="text-[12px] leading-relaxed">
                <a
                  href={caps.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="font-semibold text-primary"
                >
                  {capsTitle}, {tx(longDate(caps.decidedAt))} ↗
                </a>
              </p>
            </div>
          </div>
          {tracker.data.some((d) => d.value != null) && (
            <div className="mt-4">
              <SmallMultiplesTrend
                title={tx("Loan growth against the caps")}
                description={tx("Sector balances over the last eight weeks, rolling, against the cap in force on each date. TCMB tests fixed eight-week cycles bank by bank, so a sector reading above the line is not a breach.")}
                source={tx("Source: BDDK weekly bulletin, sector, week ending {0}; caps from TCMB macroprudential press releases since the eight-week regime began on 16 August 2025. General-purpose & vehicle = general-purpose less overdraft plus vehicle; non-SME = commercial and other less SME; FX loans converted at the same day's USD/TRY. The overdraft cap applies to limits, which are not published, so it is not charted.", { 0: tracker.latest ? longDate(tracker.latest) : "—" })}
                data={tracker.data}
                limits={tracker.limits}
                limitLabel="Cap"
                valueLabel="8-week growth"
                seriesLabels={{
                  gplveh: "General-purpose & vehicle (consumer, TL)",
                  sme: "TL loans to SMEs",
                  nonsme: "TL loans to non-SMEs",
                  fx: "FX loans, in US dollars",
                }}
                yFormat="pct"
                decimals={1}
                zeroLine
                columns={2}
                oneInk
              />
            </div>
          )}
        </SectorSection>
      )}

      {/* ── the changelog ────────────────────────────────────────────────── */}
      {changelog.length > 0 && (
        <SectorSection id="changes" title={tx("What changed")} description={tx("{0} rule changes, newest first. Each links to the instrument that made it.", {0: changelog.length})}>
          <div className="rounded-[10px] border border-border bg-card px-5 py-4">

          <div className="border-t-2 border-b border-foreground border-b-hair py-1.5 text-[11.5px] text-muted-foreground">{tx("Summarised from the instruments by an AI model · every claim carries its source ·")}{" "}
            <span className="mx-0.5 inline-block border border-positive px-1 font-mono text-[11px] font-semibold text-positive">
              ✓ {tx(nAgree)}
            </span>{" "}{tx("match the parameter parsed from the instrument ·")}{" "}
            <span className="mx-0.5 inline-block border border-negative px-1 font-mono text-[11px] font-semibold text-negative">
              ✗ {tx(nConflict)}
            </span>{" "}
            {tx(nConflict === 1 ? "conflicts" : "conflict")}{tx(" with it")}</div>

          {[...byMonth.entries()].map(([ym, items]) => (
            <div key={ym} className="border-b border-border py-3">
              <h4 className="mb-1.5 text-[12px] font-bold text-foreground">
                {tx(MONTHS[Number(ym.slice(5, 7))])} {tx(ym.slice(0, 4))}
                <span className="ml-1.5 text-[12px] font-normal text-faint">
                  {tx(items.length)}{tx(" change")}{tx(items.length === 1 ? "" : "s")}
                </span>
              </h4>
              <ul>
                {items.map((r, i) => {
                  const chip = CHIP[r.category] ?? {
                    label: "Other",
                    cls: "border-border text-muted-foreground",
                  };
                  const day = Number(r.date.slice(8, 10));
                  const mon = SHORT[Number(r.date.slice(5, 7))];
                  return (
                    <li
                      key={`${r.date}-${i}`}
                      className="grid grid-cols-[46px_1fr] items-baseline gap-x-2.5 border-t border-hair py-1.5 sm:grid-cols-[46px_72px_1fr]"
                    >
                      <span className="font-mono text-[10px] font-semibold whitespace-nowrap text-muted-foreground">
                        {tx(day)} {tx(mon)}
                      </span>
                      <span
                        className={`hidden border px-1 py-px text-center text-[12px] font-semibold whitespace-nowrap sm:inline-block ${chip.cls}`}
                      >
                        {tx(chip.label)}
                      </span>
                      <span className="col-span-2 text-[12.5px] leading-snug text-foreground sm:col-span-1">
                        {said(r)}
                        {r.agrees && (
                          <span
                            className="ml-1.5 inline-block border border-positive px-1 font-mono text-[11px] font-semibold whitespace-nowrap text-positive"
                            title={tx("Matches the parameter parsed from the instrument.")}
                          >
                            ✓ {tx(r.agrees)}
                          </span>
                        )}
                        {r.conflicts && (
                          <span
                            className="ml-1.5 inline-block border border-negative px-1 font-mono text-[11px] font-semibold whitespace-nowrap text-negative"
                            title={tx("Conflicts with the parameter parsed from the instrument.")}
                          >
                            ✗ {tx(r.conflicts)}
                          </span>
                        )}
                        <a
                          href={r.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="mt-0.5 block text-[12px] font-semibold text-primary"
                        >
                          {cited(r)} ↗
                        </a>
                      </span>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
          </div>
        </SectorSection>
      )}

      {/* ── two instruments, drawn ───────────────────────────────────────── */}
      <SectorSection id="instruments" title={tx("Policy rate and reserves")}>
      <SectorGrid>
        <SectorPanel
          title={<>{tx("The policy rate has changed ")}{tx(changes.length)}{tx(" times since ")}{tx(path[0]?.date.slice(0, 4))}</>}
          description={tx("The one-week repo auction rate.")}
        >
          <PolicyPath path={path} through={anchor ?? new Date().toISOString().slice(0, 10)} />
          <div className="mt-2 flex flex-wrap gap-4 border-t border-hair pt-1.5 font-mono text-[11.5px] text-faint">
            <span>{tx("Changes ")}<b className="font-semibold text-foreground">{tx(changes.length)}</b></span>
            {corridor && <span>{tx("Now ")}<b className="font-semibold text-foreground">{tx(pct(corridor.policy))}%</b></span>}
            {held > 0 && <span>{tx("Held ")}<b className="font-semibold text-foreground">{tx(held)}{tx(held === 1 ? " meeting" : " meetings")}</b></span>}
          </div>
        </SectorPanel>

        <SectorPanel
          title={tx("Reserves held against deposits")}
          description={tx("Required reserves ÷ deposits, weekly: what banks hold, not what the rule states.")}
        >
          <ReserveRatio series={ratios} />
          <div className="mt-2 flex flex-wrap gap-4 border-t border-hair pt-1.5 font-mono text-[11.5px] text-faint">
            {ratios.at(-1)?.fx != null && (
              <span>{tx("FX ")}<b className="font-semibold text-foreground">{tx(ratios.at(-1)!.fx!.toFixed(1))}%</b></span>
            )}
            {ratios.at(-1)?.tl != null && (
              <span>{tx("TL ")}<b className="font-semibold text-foreground">{tx(ratios.at(-1)!.tl!.toFixed(1))}%</b></span>
            )}
            {ratios[0]?.tl != null && (
              <span>{tx("TL in ")}{tx(ratios[0].date.slice(0, 4))}{" "}
                <b className="font-semibold text-foreground">{tx(ratios[0].tl!.toFixed(2))}%</b>
              </span>
            )}
          </div>
        </SectorPanel>
      </SectorGrid>
      </SectorSection>

      {/* ── in force, by section ─────────────────────────────────────────── */}
      {sections.size > 0 && (
        <SectorSection id="in-force" title={tx("In force, by section")} description={tx("The same {0} rules, grouped for reference.", {0: changelog.length})}>
          <div className="grid grid-cols-1 gap-x-8 gap-y-5 rounded-[10px] border border-border bg-card px-5 py-4 sm:grid-cols-2 xl:grid-cols-3">
            {[...sections.entries()].map(([name, items]) => (
              <div key={name}>
                <h4 className="mb-1 text-[11.5px] font-bold text-foreground">
                  {tx(name)}
                  <span className="ml-1 font-mono text-[11px] font-normal text-faint">{tx(items.length)}</span>
                </h4>
                <ul>
                  {items.map((r, i) => (
                    <li
                      key={i}
                      className="border-t border-hair py-1.5 text-[11.5px] leading-snug text-muted-foreground"
                    >
                      {said(r).length > 150 ? `${said(r).slice(0, 148)}…` : said(r)}
                      <span className="ml-1 font-mono text-[11px] whitespace-nowrap text-faint">
                        {tx(shortDate(r.date))}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}

            {/* Named, not estimated. These rules live in BDDK Tebliğ / Resmî
                Gazete: the archive lists the Gazette's acts, their figures are not read. */}
            {[
              {
                t: "Capital adequacy",
                d: "Risk weights, FX-rate forbearance in credit-risk calculations, capital floors and buffers.",
              },
              {
                t: "Credit cards",
                d: "Maximum contractual and overdue interest by balance tier, minimum-payment ratios, installment and limit rules.",
              },
            ].map((s) => (
              <div key={s.t} className="border-l-2 border-border pl-3">
                <h4 className="mb-1 text-[11.5px] font-bold text-faint">
                  {tx(s.t)}
                  <span className="ml-1.5 border border-negative px-1 py-px text-[12px] font-semibold text-negative">{tx("no source")}</span>
                </h4>
                <p className="text-[11.5px] leading-snug text-faint">
                  {tx(s.d)}{tx(" Published in")}{" "}
                  <b className="font-semibold text-muted-foreground">{tx("BDDK Tebliğ / Resmî Gazete")}</b>{tx(". The archive lists the Gazette's banking acts, but their figures are not read yet. Left empty rather than estimated.")}</p>
              </div>
            ))}
          </div>
        </SectorSection>
      )}

      {/* ── ahead / licensing / related ──────────────────────────────────── */}
      <SectorSection id="ahead" title={tx("Ahead")}>
      <SectorGrid>
        <SectorPanel title={tx("What binds next")} description={tx("Dates the instruments themselves state.")}>
          <table className="w-full border-collapse">
            <tbody>
              {bindsAhead && reserves?.bindsOn && (
                <tr>
                  <td className="border-b border-hair py-1.5 pr-3 font-mono text-[10.5px] font-semibold whitespace-nowrap text-foreground">
                    {tx(shortDate(reserves.bindsOn))}
                  </td>
                  <td className="border-b border-hair py-1.5 text-[12px] text-muted-foreground">
                    <b className="font-semibold text-foreground">{tx("FX reserve ratios")}</b>{tx(" rise to")}{" "}
                    {tx(reserves.changes.map((c) => `${pct(c.next)}%`).join(" and "))}
                    {reserves.terminated[0] && (
                      <>{tx("; the ")}{tx(pct(reserves.terminated[0].was))}{tx("% additional lira reserve on FX deposits ends")}</>
                    )}
                    .
                  </td>
                </tr>
              )}
              <tr>
                <td className="border-b border-hair py-1.5 pr-3 font-mono text-[10.5px] font-semibold text-foreground">
                  —
                </td>
                <td className="border-b border-hair py-1.5 text-[12px] text-muted-foreground">{tx("Next MPC meeting —")}{" "}
                  <b className="font-semibold text-foreground">{tx("the calendar is not held on this site.")}</b>
                </td>
              </tr>
              <tr>
                <td className="border-b border-hair py-1.5 pr-3 font-mono text-[10.5px] font-semibold text-foreground">
                  —
                </td>
                <td className="border-b border-hair py-1.5 text-[12px] text-muted-foreground">{tx("BDDK board decisions — no announced publication cadence.")}</td>
              </tr>
            </tbody>
          </table>
        </SectorPanel>

        <SectorPanel title={tx("Newly licensed banks")} description={tx("BDDK licences for banks not yet in the sector figures.")}>
          <table className="w-full border-collapse">
            <tbody>
              {lic.slice(0, 5).map((r) => (
                <tr key={r.decision.decisionNo}>
                  <td className="border-b border-hair py-1.5">
                    <span className="text-[12.5px] font-medium text-foreground">{tx(r.institution)}</span>
                    <span
                      className={`ml-1.5 inline-block border px-1 py-px align-[1px] font-mono text-[11.5px] font-semibold ${
                        r.ticker ? "border-border text-muted-foreground" : "border-warning text-warning"
                      }`}
                    >
                      {tx(r.ticker ?? "not yet reporting")}
                    </span>
                    <span className="block font-mono text-[11.5px] text-faint">
                      #{tx(r.decision.decisionNo)} · {tx(LICENCE_LABEL[r.kind])}
                    </span>
                  </td>
                  <td className="border-b border-hair py-1.5 pl-2 text-right font-mono text-[11.5px] font-semibold whitespace-nowrap tabular-nums text-muted-foreground">
                    {tx(r.decision.lagDays)}d
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-[12px] leading-snug text-muted-foreground">{tx("A licence appears here before the bank files its first statement. The lag is the time from the board's decision to its publication.")}</p>
        </SectorPanel>
      </SectorGrid>
      </SectorSection>

      <SectorSection
        id="archive"
        title={tx("The archive")}
        description={<>{tx(heldTotal.toLocaleString())}{tx(" releases, dated by the day the decision was taken. BDDK publishes its board decisions a mean of")}{" "}
          <b className="font-semibold text-foreground">{tx(meanLag)}{tx(" days")}</b>{tx(" after taking them, in irregular batches — a decision surfacing this month may be over a year old. Open any row to read the regulator's own words.")}</>}
      >
        <div className="rounded-[10px] border border-border bg-card px-5 py-4">
          <Archive rows={rows} held={heldTotal} />
        </div>
      </SectorSection>

      <SectorSection id="method" title={tx("How this page is compiled")}>
        <p className="max-w-[90ch] text-[14px] leading-relaxed text-muted-foreground">{tx("The state today and the loan growth caps are parsed from the instruments' own text, and the policy rate is checked against the central bank's published series.")}{briefing && (
          <>
            {" "}{tx("The changelog is summarised from those instruments by an AI model over")}{" "}
            {tx(briefing.item_count)}{tx(" releases, every claim source-linked and cross-checked against the parsed parameter where one exists (")}{tx(nAgree)}{tx(" match, ")}{tx(nConflict)}{tx(" conflicts).")}</>
        )}{" "}{totals.releases > 0 && (
          <>{tx("The policy rate, the corridor, the loan caps and the reserve ratios are also read by an AI model (DeepSeek) from {0} releases. A figure it reads differently is flagged, not replaced; a figure only the model found is shown, marked, only when every number it gives appears in the release text and matches the value in force.", { 0: totals.releases })}{" "}</>
        )}{tx("Capital-adequacy and credit-card rules are published in BDDK Tebliğ and the Resmî Gazete; the archive lists the Gazette's banking acts, but their figures are not read yet, so they are left empty. Reserves ÷ deposits come from the weekly BDDK bulletin, and decision dates are parsed from BDDK titles.")}</p>
      </SectorSection>

      <ReportDirectory
        title="Related"
        links={[
          { href: "/funding", title: "Funding and liquidity", description: "Reserves at the central bank, deposits and liquidity" },
          { href: "/rates", title: "Rates", description: "Deposit and loan rates against the policy rate" },
          { href: "/news", title: "News", description: "Filings, data and headlines, hour by hour" },
        ]}
      />
      <SectorFooter />
    </SectorReport>
  );
}
