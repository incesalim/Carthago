/**
 * /ownership view model: KAP's shareholder and subsidiary rows plus each
 * bank's latest audited assets → who owns the sector, bank by bank, and what
 * the banks own. Pure, so the whole page is testable from rows.
 *
 * Every figure follows the rows. The registry (ownership-registry.json) only
 * says who a filed name belongs to; an unlisted holder keeps its filed name
 * and the neutral colour, and healthcheck.py names it for us to add.
 */
import registry from "./ownership-registry.json";
import { BANK_TYPE_BY_TICKER, bankDisplayName } from "./bank_names";
import { titleCaseTr, type KapOwnershipRowWithBank } from "./kap";
import { isResidualHolder, isTotalRow } from "./kap-labels";
import { type Company, type HolderLine, type Kind, type OwnedBank, type OwnerKind, type Segment } from "./ownership-kinds";
import { COMPANY_NAMES, JOINT, LINES, foldName } from "./ownership-companies";

type Lang = "tr" | "en";
interface RegOwner { tr: string; en: string; kind: OwnerKind; country?: string }
const OWNERS = registry.owners as Record<string, RegOwner>;
const SHORT = registry.short as unknown as Record<string, [string, string]>;
const COUNTRIES = registry.countries as unknown as Record<string, [string, string]>;
const SPLITS = registry.splits as unknown as Record<string, { parts: Record<string, number> }>;
const HOLDERS = Object.entries(registry.holders as Record<string, string>).sort((a, b) => b[0].length - a[0].length);
const pick = (v: [string, string], l: Lang) => v[l === "tr" ? 0 : 1];

export interface OwnerTotal { owner: string; name: string; short: string; kind: OwnerKind; country: string | null; share: number; banks: string[] }
export interface CountryTotal { code: string; name: string; share: number; banks: string[] }
export interface JointInstitution { id: string; name: string; what: string; bank: boolean; total: number; links: { ticker: string; pct: number }[] }
export interface OwnershipView {
  banks: OwnedBank[];
  /** Share of the banks' assets by kind of owner, percent; null without assets. */
  totals: Record<Kind, number> | null;
  owners: OwnerTotal[]; countries: CountryTotal[];
  /** Percent of the foreign share held from Gulf countries. */
  gulfShare: number | null;
  lines: { id: string; name: string; banks: number }[];
  joint: JointInstitution[];
  missing: string[];
  /** Share of all held banks' assets covered by the banks shown. */
  coverage: number | null;
  latestFiling: string | null;
  unmapped: { ticker: string; holder: string; pct: number }[];
}

/** KAP files 99.99999996 and 1e-8 for "all" and "one share". */
const VISIBLE = 0.05;

function stripLegal(name: string): string {
  return name.replace(/\s+/g, " ").trim()
    .replace(/,?\s*(A\.?\s?Ş\.?|A\.\s?O\.?|T\.A\.Ş\.?|ANONİM ŞİRKETİ|Anonim Şirketi|AŞ)$/u, "").trim();
}

export function companyName(filed: string, l: Lang): string {
  const fold = foldName(filed);
  const winding = /^TASFIYE HALINDE /.test(fold);
  const known = COMPANY_NAMES.find(([re]) => re.test(fold.replace(/^TASFIYE HALINDE /, "")));
  const base = known ? known[1][l] : titleCaseTr(stripLegal(filed.replace(/^\s*tasf[iİ]ye hal[iİ]nde\s+/iu, "")));
  return winding ? `${base} (${l === "tr" ? "tasfiyede" : "in liquidation"})` : base;
}

/** "(doğrudan+dolaylı sahiplik oranı %100)": the filed ratio is the direct part only. */
function effectivePct(ratio: number | null, relation: string | null): number | null {
  const m = /sahiplik oranı %\s*(\d+(?:[.,]\d+)?)/iu.exec(relation ?? "");
  return m ? Number(m[1].replace(",", ".")) : ratio;
}

const isIndexFund = (fold: string) => /PORTFOY .*\b(YATIRIM FONU|FONU)$/.test(fold);
export function ownerKeyOf(holder: string | null): string | null {
  const fold = foldName(holder);
  return HOLDERS.find(([prefix]) => `${fold} `.startsWith(prefix))?.[1] ?? null;
}

const FALLBACK_KIND: Record<string, OwnerKind> = { "10006": "state", "10007": "foreign" };

export function buildOwnershipView(
  rows: readonly KapOwnershipRowWithBank[], assets: Readonly<Record<string, number | null>>, l: Lang,
): OwnershipView {
  const byBank = new Map<string, KapOwnershipRowWithBank[]>();
  for (const r of rows) byBank.set(r.bank_ticker, [...(byBank.get(r.bank_ticker) ?? []), r]);

  const restName = l === "tr" ? "Diğer ortaklar" : "Other shareholders";
  const segmentOf = (key: string, pct: number): Segment => {
    const o = OWNERS[key];
    return { owner: key, name: o[l], short: SHORT[key] ? pick(SHORT[key], l) : o[l], kind: o.kind, country: o.country ?? null, countryName: o.country ? pick(COUNTRIES[o.country], l) : null, pct };
  };

  const unmapped: OwnershipView["unmapped"] = [];
  const jointLinks = new Map<string, { ticker: string; pct: number }[]>();
  const banks: OwnedBank[] = [];
  let latestFiling: string | null = null;

  for (const [ticker, bankRows] of byBank) {
    const grid = bankRows.filter((r) => r.item === "shareholder" && !isTotalRow(r.holder));
    if (grid.length === 0) continue;
    const segs = new Map<string, Segment>();
    const add = (id: string, s: Segment) => {
      const prev = segs.get(id);
      if (prev) prev.pct += s.pct; else segs.set(id, s);
    };
    const rest = (pct: number): Segment => ({ owner: null, name: restName, short: l === "tr" ? "Diğer" : "Other", kind: "rest", country: null, countryName: null, pct });
    const holders: HolderLine[] = [];
    let asOf: string | null = null;
    for (const r of grid) {
      if (r.as_of && (!asOf || r.as_of > asOf)) asOf = r.as_of;
      const fold = foldName(r.holder), pct = r.ratio_pct ?? 0;
      if (isResidualHolder(r.holder)) {
        add("rest", rest(pct));
        holders.push({ name: restName, kind: "rest", pct: r.ratio_pct, split: null });
        continue;
      }
      const filed = titleCaseTr(stripLegal(r.holder ?? "—"));
      const split = Object.entries(SPLITS).find(([k]) => fold.startsWith(k));
      if (split) {
        const parts = Object.entries(split[1].parts);
        for (const [key, part] of parts) add(key, segmentOf(key, pct * part));
        holders.push({ name: filed, kind: OWNERS[parts[0][0]].kind, pct: r.ratio_pct, split: parts.map(([k]) => OWNERS[k][l]).join(", ") });
        continue;
      }
      const key = isIndexFund(fold) ? null : ownerKeyOf(r.holder);
      if (key) add(key, segmentOf(key, pct));
      else {
        // An index fund is held for its investors; an unlisted holder waits
        // for a registry entry. Neither is given a kind it was not given.
        if (!isIndexFund(fold) && pct >= 1) unmapped.push({ ticker, holder: r.holder ?? "", pct });
        add("rest", rest(pct));
      }
      holders.push({ name: filed, kind: key ? OWNERS[key].kind : "rest", pct: r.ratio_pct, split: null });
    }
    if (asOf && (!latestFiling || asOf > latestFiling)) latestFiling = asOf;
    const segments = [...segs.values()].filter((s) => s.pct >= VISIBLE)
      .sort((a, b) => Number(a.kind === "rest") - Number(b.kind === "rest") || b.pct - a.pct || a.name.localeCompare(b.name, "tr"));
    const lead = segments.find((s) => s.kind !== "rest") ?? null;

    const companies: Record<string, Company[]> = {}, joint: Company[] = [];
    let nCompanies = 0;
    for (const r of bankRows) {
      if (r.item !== "subsidiary" || isTotalRow(r.holder) || isResidualHolder(r.holder) || !r.holder) continue;
      nCompanies++;
      const fold = foldName(r.holder), pct = effectivePct(r.ratio_pct, r.relation);
      const j = JOINT.find((x) => x.match.test(fold));
      if (j) {
        joint.push({ name: j.name[l], pct });
        if (pct != null) jointLinks.set(j.id, [...(jointLinks.get(j.id) ?? []), { ticker, pct }]);
        continue;
      }
      const line = LINES.find((x) => x.match.test(fold))!;
      (companies[line.id] ??= []).push({ name: companyName(r.holder, l), pct });
    }
    for (const list of [...Object.values(companies), joint]) list.sort((a, b) => (b.pct ?? -1) - (a.pct ?? -1) || a.name.localeCompare(b.name, "tr"));
    holders.sort((a, b) => Number(a.name === restName) - Number(b.name === restName) || (b.pct ?? -1) - (a.pct ?? -1) || a.name.localeCompare(b.name, "tr"));
    banks.push({
      ticker, name: bankDisplayName(ticker), assets: assets[ticker] ?? null, weight: 0,
      kind: (lead?.kind as OwnerKind | undefined) ?? FALLBACK_KIND[BANK_TYPE_BY_TICKER[ticker]] ?? "private",
      lead, segments, holders, asOf, companies, nCompanies, joint,
    });
  }

  const total = banks.reduce((n, b) => n + (b.assets ?? 0), 0);
  for (const b of banks) b.weight = total > 0 ? (100 * (b.assets ?? 0)) / total : 0;
  banks.sort((a, b) => b.weight - a.weight || a.name.localeCompare(b.name, "tr"));

  const sums: Record<Kind, number> = { state: 0, private: 0, foreign: 0, rest: 0 };
  const owners = new Map<string, OwnerTotal>(), countries = new Map<string, CountryTotal>();
  for (const b of banks) for (const s of b.segments) {
    const x = (b.weight * s.pct) / 100;
    sums[s.kind] += x;
    if (!s.owner || s.kind === "rest") continue;
    const o = owners.get(s.owner) ?? { owner: s.owner, name: s.name, short: s.short, kind: s.kind, country: s.country, share: 0, banks: [] };
    o.share += x; o.banks.push(b.ticker); owners.set(s.owner, o);
    if (!s.country) continue;
    const c = countries.get(s.country) ?? { code: s.country, name: s.countryName ?? s.country, share: 0, banks: [] };
    c.share += x; if (!c.banks.includes(b.ticker)) c.banks.push(b.ticker);
    countries.set(s.country, c);
  }
  const all = sums.state + sums.private + sums.foreign + sums.rest;
  const totals = all > 0 ? { state: 100 * sums.state / all, private: 100 * sums.private / all, foreign: 100 * sums.foreign / all, rest: 100 * sums.rest / all } : null;
  const byShare = <T extends { share: number; name: string }>(a: T, b: T) => b.share - a.share || a.name.localeCompare(b.name, "tr");
  const gulf = [...countries.values()].filter((c) => registry.gulf.includes(c.code)).reduce((n, c) => n + c.share, 0);

  const joint: JointInstitution[] = JOINT.flatMap((j) => {
    const links = jointLinks.get(j.id);
    if (!links) return [];
    links.sort((a, b) => b.pct - a.pct || bankDisplayName(a.ticker).localeCompare(bankDisplayName(b.ticker), "tr"));
    return [{ id: j.id, name: j.name[l], what: j.what[l], bank: !!j.bank, total: links.reduce((n, x) => n + x.pct, 0), links }];
  }).sort((a, b) => b.total - a.total || a.name.localeCompare(b.name, "tr"));

  const shown = new Set(banks.map((b) => b.ticker));
  const heldTotal = Object.values(assets).reduce<number>((n, v) => n + (v ?? 0), 0);
  return {
    banks, totals, joint, unmapped, latestFiling,
    owners: [...owners.values()].sort(byShare), countries: [...countries.values()].sort(byShare),
    gulfShare: sums.foreign > 0 ? (100 * gulf) / sums.foreign : null,
    lines: LINES.map((x) => ({ id: x.id, name: x.name[l], banks: banks.filter((b) => b.companies[x.id]).length })),
    missing: Object.keys(assets).filter((t) => !shown.has(t)).sort((a, b) => (assets[b] ?? 0) - (assets[a] ?? 0) || a.localeCompare(b)),
    coverage: heldTotal > 0 ? (100 * total) / heldTotal : null,
  };
}
